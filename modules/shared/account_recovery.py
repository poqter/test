"""Server-side account recovery. Never return a temporary Auth session to the app shell."""
from __future__ import annotations

from datetime import datetime
import hmac
import re
import time
from uuid import UUID

from .hwarang_auth import HwarangAuthError, TemporaryPasswordRequired

METHODS = ("기존 등록 연락처로 통화", "대면 확인", "소속 책임자 확인")
REASONS = {"forgot": "비밀번호 분실", "expired": "임시 비밀번호 만료·재발급",
           "lost_email": "기존 이메일 사용 불가", "wrong_email": "등록 이메일 오입력"}
ACTIONS = {"temporary": "임시 비밀번호 설정", "resend": "등록 이메일로 재설정 메일 보내기",
           "email": "이메일 변경 후 복구 메일 보내기"}
AUDIT = "/rest/v1/hwarang_account_recovery_audit"
INVALID = "아이디 또는 비밀번호를 확인해 주세요."
STALE = "임시 비밀번호가 만료되었거나 변경되었습니다. 다시 로그인하거나 관리자에게 재발급을 요청해 주세요."
UNKNOWN = "처리 결과를 확인하지 못했습니다. 다시 실행하기 전에 복구 이력을 확인해 주세요."


def _derive(key, value, purpose):
    # Use a separate random, server-only key per issuance. Supabase still owns
    # password hashing, throttling and verification. The raw temporary input
    # cannot sign in directly at the Auth API or via the Android widget.
    return hmac.digest(UUID(str(key)).bytes, purpose + value.encode("utf-8"), "sha256")


def _wrapped(key, password):
    return "Hw1!" + _derive(key, password, b"hwarang/temp/v1\0").hex()


def _deadline(row):
    try:
        return datetime.fromisoformat(row["temporary_until"].replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError, AttributeError, KeyError):
        raise HwarangAuthError(STALE) from None


def start_change(auth, row, login_id, password):
    key = row.get("temporary_key")
    uid = str(row["user_id"])
    if not key or not row.get("auth_email") or not password or len(password) > 128:
        raise HwarangAuthError(INVALID)
    token = auth._request("POST", "/auth/v1/token", params={"grant_type": "password"},
                          json={"email": row["auth_email"], "password": _wrapped(key, password)})
    try:
        if not isinstance(token, dict) or not token.get("access_token") or (token.get("user") or {}).get("id") != uid:
            raise HwarangAuthError(INVALID)
        expires = min(_deadline(row), time.time() + min(600, int(token.get("expires_in") or 600)))
        if expires <= time.time():
            raise HwarangAuthError(STALE)
        context = auth._workspace_context(uid) or {}
        profile = context.get("profile") or {}
        if (profile.get("id") != uid or not profile.get("is_active")
                or not context.get("app_access", {}).get("workspace")):
            raise HwarangAuthError("이 계정은 WORKSPACE를 이용할 수 없습니다.")
    except HwarangAuthError:
        if isinstance(token, dict):
            auth.sign_out(token)
        raise
    # A separate proof lets us reject reuse without retaining the submitted
    # password or the password used by the Auth API.
    raise TemporaryPasswordRequired({
        "user_id": uid, "login_id": login_id, "access_token": token["access_token"],
        "expires_at": expires, "proof": _derive(key, password, b"reuse\0"),
        "issue": _derive(key, uid, b"issue\0"),
    })


def finish_change(auth, challenge, password):
    from .account_security import password_validation_error
    if time.time() >= challenge["expires_at"]:
        raise HwarangAuthError(STALE, code="stale_temporary")
    error = password_validation_error(password, password)
    if error:
        raise HwarangAuthError(error)
    row = auth._login_bootstrap(challenge["login_id"]) or {}
    uid = challenge["user_id"]
    key = row.get("temporary_key")
    if (not key or row.get("user_id") != uid or not row.get("is_active") or _deadline(row) <= time.time()
            or not hmac.compare_digest(_derive(key, uid, b"issue\0"), challenge["issue"])):
        raise HwarangAuthError(STALE, code="stale_temporary")
    if hmac.compare_digest(_derive(key, password, b"reuse\0"), challenge["proof"]):
        raise HwarangAuthError("임시 비밀번호와 다른 새 비밀번호를 입력해 주세요.")
    token = challenge["access_token"]
    try:
        result = auth._request("PUT", "/auth/v1/user", access_token=token, json={"password": password})
    except HwarangAuthError as exc:
        if exc.status in (401, 403):
            raise HwarangAuthError(STALE, code="stale_temporary") from None
        if exc.code == "transport_error" or (exc.status or 0) >= 500:
            raise HwarangAuthError("저장 결과가 불확실합니다. 새 비밀번호로 다시 로그인해 주세요.",
                                   code="stale_temporary") from None
        raise
    if not isinstance(result, dict) or (result.get("user") or result).get("id") != uid:
        raise HwarangAuthError("변경 결과를 확인하지 못했습니다. 다시 로그인해 주세요.", code="stale_temporary")
    try:
        auth._request("POST", "/auth/v1/logout", access_token=token, params={"scope": "global"})
    except HwarangAuthError:
        # No refresh token is retained. Auth revoked the other sessions on change.
        return False
    return True


def _actor(auth, state, target):
    actor = (state.get("profile") or {}).get("id")
    if not actor or not state.get("access_token") or not target or target == actor:
        raise HwarangAuthError("다른 이용자 계정을 선택해 주세요. 본인 계정은 ‘내 계정’에서 변경할 수 있습니다.")
    auth._assert_credential_current(state)
    profile = auth._require_super_admin(actor)
    if profile.get("id") != actor:
        raise HwarangAuthError("관리자 인증을 다시 확인해 주세요.")
    return profile


def _reauthenticate(auth, actor, password):
    if not password or not actor.get("auth_email"):
        raise HwarangAuthError("최고관리자 본인의 현재 비밀번호를 확인해 주세요.")
    try:
        token = auth._request("POST", "/auth/v1/token", params={"grant_type": "password"},
                              json={"email": actor["auth_email"], "password": password})
    except HwarangAuthError as exc:
        if exc.status in (400, 401, 403):
            raise HwarangAuthError("최고관리자 본인의 현재 비밀번호를 확인해 주세요.") from None
        raise
    if not isinstance(token, dict) or not token.get("access_token"):
        raise HwarangAuthError("관리자 인증을 확인하지 못했습니다.")
    try:
        if (token.get("user") or {}).get("id") != actor["id"]:
            raise HwarangAuthError("관리자 계정이 일치하지 않습니다.")
    finally:
        auth.sign_out(token)  # local only, never the administrator's working session


def history(auth, state, target):
    _actor(auth, state, target)
    rows = auth._request("GET", AUDIT, admin=True, params={
        "target_id": "eq." + target, "order": "created_at.desc", "limit": "10",
        "select": "created_at,action_code,reason_code,verification_method,status,mail_status,closed_at,expires_at,"
                  "actor:profiles!hwarang_account_recovery_audit_actor_id_fkey(display_name)"})
    if not isinstance(rows, list):
        raise HwarangAuthError("계정 복구 이력을 불러오지 못했습니다.")
    return rows


def _receipt(auth, request_id, uid):
    rows = auth._request("GET", AUDIT, admin=True, params={
        "id": "eq." + request_id, "target_id": "eq." + uid, "select": "status,closed_at,expires_at", "limit": "1"})
    return rows[0] if isinstance(rows, list) and rows else {}


def _record(auth, request_id, expected, changes):
    try:
        rows = auth._request("PATCH", AUDIT, admin=True, params={
            "id": "eq." + request_id, "status": "eq." + expected, "select": "status,mail_status"},
            json=changes, prefer="return=representation")
        return bool(rows and len(rows) == 1)
    except HwarangAuthError:
        return False


def _apply_auth_change(auth, uid, request_id, payload):
    # The deferred database trigger commits the audit receipt in the very
    # transaction that changes the password/email. Never repeat an uncertain PUT.
    failure = None
    try:
        auth._request("PUT", "/auth/v1/admin/users/" + uid, admin=True,
                      json={**payload, "app_metadata": {"hw_recovery_receipt": request_id}})
    except HwarangAuthError as exc:
        failure = exc
    try:
        receipt = _receipt(auth, request_id, uid)
    except HwarangAuthError:
        raise HwarangAuthError(UNKNOWN) from None
    if receipt.get("status") == "applied" and not receipt.get("closed_at"):
        return receipt
    if failure and failure.status and 400 <= failure.status < 500:
        _record(auth, request_id, "pending", {"status": "failed", "temporary_key": None})
        if failure.code in ("email_exists", "user_already_exists"):
            raise HwarangAuthError("이미 다른 계정에서 사용하는 이메일입니다. 창을 닫고 다시 열어 주세요.")
        raise HwarangAuthError("계정 변경이 거절되었습니다. 입력 내용과 계정 상태를 확인하고 창을 다시 열어 주세요.")
    raise HwarangAuthError(UNKNOWN)


def admin_recover(auth, state, target, *, request_id, action, login, method, reason,
                  admin_password, value="", confirm=""):
    from .account_security import password_validation_error, request_recovery
    actor = _actor(auth, state, target)
    profile = auth._profile_by_id(target) or {}
    if profile.get("id") != target or not profile.get("is_active") or not login or login != profile.get("login_id"):
        raise HwarangAuthError("활성 계정과 대상 로그인 아이디를 확인해 주세요.")
    if method not in METHODS or reason not in REASONS or action not in ACTIONS:
        raise HwarangAuthError("본인 확인 방법과 처리 사유를 선택해 주세요.")
    email = (profile.get("auth_email") or "").strip().lower()
    if action == "temporary":
        error = password_validation_error(value, confirm)
        if error:
            raise HwarangAuthError(error.replace("새 비밀번호", "임시 비밀번호"))
        if value != value.strip() or value.casefold() == login.casefold() or value == admin_password:
            raise HwarangAuthError("앞뒤 공백 없이 아이디 및 관리자 비밀번호와 다른 임시 비밀번호를 입력해 주세요.")
    elif action == "email":
        new_email = value.strip().lower()
        if (not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", new_email) or len(new_email) > 254
                or new_email != confirm.strip().lower()):
            raise HwarangAuthError("새 이메일 주소와 확인란을 정확히 입력해 주세요.")
        if new_email == email:
            raise HwarangAuthError("기존 주소와 같습니다. ‘등록 이메일로 재설정 메일 보내기’를 선택해 주세요.")
        email = new_email
    if not email:
        raise HwarangAuthError("등록 이메일을 확인할 수 없습니다. 먼저 이메일을 복구해 주세요.")
    _reauthenticate(auth, actor, admin_password)
    try:
        reservation = auth._request("POST", "/rest/v1/rpc/begin_hwarang_recovery", admin=True, json={
            "p_request": request_id, "p_actor": actor["id"], "p_target": target, "p_login": login,
            "p_action": action, "p_method": method, "p_reason": reason})
    except HwarangAuthError as exc:
        if exc.code == "P0001":
            raise HwarangAuthError("권한과 계정 상태를 확인해 주세요. 방금 요청했다면 이력을 먼저 확인해 주세요.") from None
        raise
    if not isinstance(reservation, dict) or reservation.get("id") != request_id:
        raise HwarangAuthError(UNKNOWN)
    if action == "temporary":
        if not reservation.get("temporary_key"):
            raise HwarangAuthError(UNKNOWN)
        result = _apply_auth_change(auth, target, request_id, {"password": _wrapped(reservation["temporary_key"], value)})
        if not result.get("expires_at"):
            raise HwarangAuthError(UNKNOWN)
        return "success", "임시 비밀번호를 설정했습니다. 24시간 안에 로그인해 새 비밀번호를 설정하도록 안내해 주세요."
    if action == "email":
        _apply_auth_change(auth, target, request_id, {"email": email, "email_confirm": True})
    prefix = "이메일을 변경했습니다. " if action == "email" else ""
    expected = "applied" if action == "email" else "pending"
    try:
        user = auth._auth_user_by_id(target)
        if user.get("id") != target or (user.get("email") or "").lower() != email:
            raise HwarangAuthError("등록 주소가 달라졌습니다.", status=409)
        request_recovery(auth, email)
        mail_status = "requested"
    except HwarangAuthError as exc:
        mail_status = "failed" if exc.status and exc.status < 500 else "unknown"
    changes = {"mail_status": mail_status}
    if action == "resend":
        changes["status"] = "failed" if mail_status == "failed" else "applied"
    recorded = _record(auth, request_id, expected, changes)
    if mail_status != "requested":
        msg = ("메일 요청이 거절되었습니다." if mail_status == "failed" else "메일 발송 여부를 확인하지 못했습니다.")
        return "warning", prefix + msg + " 메일함 확인 후 필요하면 등록 이메일로 발송을 다시 요청해 주세요."
    message = prefix + "등록 이메일로 비밀번호 재설정 메일을 요청했습니다."
    if not recorded:
        return "warning", message + " 이력 저장 결과를 확인하지 못했습니다. 중복 발송에 주의해 주세요."
    return "success", message
