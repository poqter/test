"""Supabase email recovery and account settings; no SMTP secret is needed here."""
from __future__ import annotations

from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo
import re
import time
import streamlit as st
from .hwarang_auth import HwarangAuthError, HwarangAuthService
from .identity_state import clear_protected_state
from .account_recovery import ACTIONS, METHODS, REASONS, admin_recover, finish_change, history

WORKSPACE_URL = "https://hwarang-workspace.streamlit.app/"


def password_valid(value: str) -> bool:
    return 8 <= len(value) <= 128 and bool(re.search(r"[A-Za-z]", value)) and bool(re.search(r"\d", value))


def password_validation_error(value: str, confirm: str, *, current: str | None = None) -> str | None:
    """Report the failed rule without logging or modifying any password."""
    if current is not None and not current:
        return "현재 비밀번호를 입력해 주세요."
    if not 8 <= len(value) <= 128:
        return "새 비밀번호는 8~128자로 입력해 주세요."
    if not re.search(r"[A-Za-z]", value):
        return "새 비밀번호에 영문을 하나 이상 포함해 주세요."
    if not re.search(r"\d", value):
        return "새 비밀번호에 숫자를 하나 이상 포함해 주세요."
    if value != confirm:
        return "새 비밀번호와 확인란이 일치하지 않습니다."
    if current is not None and value == current:
        return "현재와 다른 새 비밀번호를 입력해 주세요."
    return None


def account_error_message(exc: HwarangAuthError) -> str:
    message = str(exc)
    if exc.status is not None:
        message += f" (진단: HTTP {exc.status}" + (f" · {exc.code}" if exc.code else "") + ")"
    return message


def request_recovery(auth: HwarangAuthService, email: str) -> None:
    email = email.strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HwarangAuthError("등록된 이메일 주소를 입력해 주세요.")
    # GoTrue owns account enumeration protection and rate limits. Never look up
    # arbitrary login IDs using the service credential on this public surface.
    auth._request("POST", "/auth/v1/recover", params={"redirect_to": WORKSPACE_URL}, json={"email": email})


@st.dialog("비밀번호 찾기")
def recovery_dialog(auth: HwarangAuthService) -> None:
    st.write("내 계정에 등록한 이메일 주소로 재설정 링크를 보내드립니다.")
    st.caption("임시 비밀번호를 받았다면 로그인 화면에서 아이디와 함께 입력한 뒤 새 비밀번호를 설정하세요.")
    with st.form("hw_recovery_request"):
        email = st.text_input("등록 이메일", placeholder="name@example.com")
        sent = st.form_submit_button("재설정 메일 받기", use_container_width=True, type="primary")
    if sent:
        if time.time() - float(st.session_state.get("hw_recovery_sent_at", 0)) < 60:
            st.info("같은 화면에서 다시 요청하려면 이전 요청 후 1분이 지나야 합니다. 스팸함도 확인해 주세요.")
            return
        try:
            request_recovery(auth, email)
            st.session_state["hw_recovery_sent_at"] = time.time()
            st.success("등록된 계정이 있다면 재설정 메일을 보냈습니다. 메일함과 스팸함을 확인해 주세요.")
        except HwarangAuthError as exc:
            st.error(account_error_message(exc))
    st.link_button("이메일을 사용할 수 없어요 · 관리자 문의", "https://open.kakao.com/o/sFxdv4Rf")


def render_recovery_entry(auth: HwarangAuthService) -> bool:
    """Only accept an explicitly recovery-scoped OTP; never create a login state.

    Verify on a button click, not a GET/render: mail scanners must not consume it.
    A dedicated query value is removed immediately after successful exchange.
    """
    raw = str(st.query_params.get("recovery_token", "") or "")
    recovery = st.session_state.get("hw_password_recovery")
    if not raw and not recovery:
        return False
    st.title("비밀번호 재설정")
    if not recovery:
        st.write("새 비밀번호를 설정하려면 이메일 인증을 확인해 주세요.")
        if st.button("인증 확인하고 계속", type="primary"):
            try:
                if not re.fullmatch(r"[A-Za-z0-9_-]{20,512}", raw):
                    raise HwarangAuthError("재설정 링크가 올바르지 않습니다.")
                data = auth._request("POST", "/auth/v1/verify", json={"token_hash": raw, "type": "recovery"})
                if not isinstance(data, dict) or not data.get("access_token") or not (data.get("user") or {}).get("id"):
                    raise HwarangAuthError("이메일 인증을 확인할 수 없습니다.")
                st.session_state["hw_password_recovery"] = {"access_token": data["access_token"],
                    "user_id": data["user"]["id"], "expires_at": time.time() + min(int(data.get("expires_in") or 600), 600)}
                st.query_params.clear()
                st.rerun()
            except HwarangAuthError:
                st.error("이미 사용했거나 만료된 링크입니다. 로그인 화면에서 재설정 메일을 다시 요청해 주세요.")
        if st.button("로그인 화면으로 · 메일 다시 요청"):
            st.query_params.clear(); st.session_state.pop("hw_password_recovery", None); st.rerun()
        return True
    if time.time() >= recovery["expires_at"]:
        st.session_state.pop("hw_password_recovery", None)
        st.error("인증 시간이 만료됐습니다. 재설정 메일을 다시 요청해 주세요.")
        if st.button("로그인 화면으로"):
            st.query_params.clear(); st.rerun()
        return True
    with st.form("hw_recovery_password"):
        st.caption("새 비밀번호: 8~128자, 영문과 숫자를 각각 하나 이상 포함해 주세요.")
        password = st.text_input("새 비밀번호", type="password", key="hw_reset_new_password")
        confirm = st.text_input("새 비밀번호 확인", type="password", key="hw_reset_confirm_password")
        submitted = st.form_submit_button("새 비밀번호 저장", type="primary", use_container_width=True)
    if submitted:
        validation_error = password_validation_error(password, confirm)
        if validation_error:
            st.error(validation_error)
            return True
        try:
            auth._request("PUT", "/auth/v1/user", access_token=recovery["access_token"], json={"password": password})
            try:
                auth._request("POST", "/auth/v1/logout", access_token=recovery["access_token"], params={"scope": "global"})
            except HwarangAuthError:
                pass  # Migration 19 independently invalidates old app identities.
            clear_protected_state(st.session_state)
            st.session_state["device_action"] = "clear"
            st.session_state["hw_account_flash"] = "비밀번호를 변경했습니다. 새 비밀번호로 로그인해 주세요."
            st.rerun()
        except HwarangAuthError as exc:
            st.error(account_error_message(exc))
    return True


@st.dialog("내 계정", width="large")
def account_dialog(auth: HwarangAuthService) -> None:
    state = st.session_state.get("hwarang_auth") or {}
    profile = state.get("profile") or {}
    uid = str(profile.get("id") or "")
    if not uid:
        st.error("다시 로그인해 주세요."); return
    try:
        user = auth._request("GET", "/auth/v1/user", access_token=state.get("access_token"))
    except HwarangAuthError as exc:
        st.error(str(exc)); return
    st.write(f"**{profile.get('display_name') or ''} · {profile.get('login_id') or ''}**")
    st.write("등록 이메일: " + str(user.get("email") or "미등록"))
    st.caption("이 이메일을 현재 사용할 수 있는지 확인해 주세요. 가입 당시 인증 완료 표시만으로 실제 수신 여부를 알 수는 없습니다.")
    if st.button("모든 기기 로그아웃"):
        from modules.activity.device import revoke
        try:
            revoke(auth, all_devices=True)
            from datetime import datetime, timezone
            auth._request("POST","/rest/v1/hwarang_account_security",admin=True,
                          json={"user_id":uid,"credentials_changed_at":datetime.now(timezone.utc).isoformat()},
                          prefer="resolution=merge-duplicates")
            auth._request("POST","/auth/v1/logout",access_token=state["access_token"],params={"scope":"global"})
            st.session_state.clear()
            st.session_state["device_action"]="clear"
            st.rerun()
        except HwarangAuthError as exc:
            st.error(str(exc))
    from .self_affiliation import account_managers
    account_managers(auth, state)
    tabs = st.tabs(["비밀번호 변경", "이메일 변경"])
    with tabs[0], st.form("hw_account_password"):
        st.caption("새 비밀번호: 8~128자, 영문과 숫자를 각각 하나 이상 포함하고 현재 비밀번호와 달라야 합니다.")
        current = st.text_input("현재 비밀번호", type="password", key="hw_account_current_password")
        password = st.text_input("새 비밀번호", type="password", key="hw_account_new_password")
        confirm = st.text_input("새 비밀번호 확인", type="password", key="hw_account_confirm_password")
        save = st.form_submit_button("비밀번호 변경", type="primary")
    if save:
        validation_error = password_validation_error(password, confirm, current=current)
        if validation_error:
            st.error(validation_error); return
        try:
            verified = auth.sign_in(str(profile.get("login_id") or ""), current)
            if str((verified.get("profile") or {}).get("id") or "") != uid:
                raise HwarangAuthError("현재 로그인한 계정의 인증 정보를 확인하지 못했습니다. 다시 로그인해 주세요.")
            auth._request("PUT", "/auth/v1/user", access_token=verified["access_token"], json={"password": password})
            try:
                auth._request("POST", "/auth/v1/logout", access_token=verified["access_token"], params={"scope": "global"})
            except HwarangAuthError:
                pass
            st.session_state.clear()
            st.session_state["hw_account_flash"] = "비밀번호를 변경했습니다. 새 비밀번호로 다시 로그인해 주세요."
            st.rerun()
        except HwarangAuthError as exc:
            st.error(account_error_message(exc))
    with tabs[1], st.form("hw_account_email"):
        st.caption("현재 비밀번호를 확인한 뒤 이메일 변경을 요청합니다. Supabase에서 발송한 인증 메일을 확인해야 변경이 완료됩니다.")
        current_email_password = st.text_input("현재 비밀번호", type="password", key="hw_email_current_password")
        email = st.text_input("새 이메일", placeholder="name@example.com")
        change = st.form_submit_button("이메일 변경 인증 요청")
    if change:
        try:
            if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email.strip()):
                raise HwarangAuthError("이메일 형식을 확인해 주세요.")
            verified = auth.sign_in(str(profile.get("login_id") or ""), current_email_password)
            auth._request("PUT", "/auth/v1/user", access_token=verified["access_token"],
                          params={"redirect_to": WORKSPACE_URL}, json={"email": email.strip().lower()})
            st.success("이메일 변경 인증을 요청했습니다. 현재·새 이메일로 받은 안내를 확인한 뒤 다시 로그인해 주세요.")
        except HwarangAuthError as exc:
            st.error(str(exc))


def _leave_temporary(auth, *, message=None):
    if not message:
        auth.sign_out(st.session_state.get("hw_temporary_change"))
    clear_protected_state(st.session_state)
    st.session_state["device_action"] = "clear"
    if message:
        st.session_state["hw_account_flash"] = message
    st.rerun()


def render_temporary_change(auth):
    """The session has no profile, business permissions, refresh token or device handle."""
    challenge = st.session_state["hw_temporary_change"]
    with st.container(key="hw_first_password", width=510, border=True):
        st.caption("화랑 WORKSPACE  ·  계정 보안")
        st.subheader("새 비밀번호 설정")
        if time.time() >= challenge["expires_at"]:
            st.warning("변경 시간이 지났습니다. 다시 로그인해 주세요.")
            if st.button("로그인 화면으로"):
                _leave_temporary(auth)
            return
        st.write("임시 비밀번호로 인증했습니다. 업무를 시작하려면 본인만 아는 비밀번호로 변경해 주세요.")
        with st.form("hw_temporary_password"):
            st.caption("영문과 숫자를 포함한 8~128자 · 임시 비밀번호와 다르게 입력해 주세요.")
            value = st.text_input("새 비밀번호", type="password", autocomplete="new-password",
                                  key="hw_temp_new", max_chars=128)
            confirm = st.text_input("새 비밀번호 확인", type="password", autocomplete="new-password",
                                    key="hw_temp_confirm", max_chars=128)
            save = st.form_submit_button("새 비밀번호 저장", type="primary", width="stretch")
        if save:
            error = password_validation_error(value, confirm)
            if error:
                st.error(error)
            else:
                try:
                    signed_out = finish_change(auth, challenge, value)
                    msg = "비밀번호를 변경했습니다. 새 비밀번호로 다시 로그인해 주세요."
                    if not signed_out:
                        msg += " 인증 세션의 로그아웃 결과는 확인되지 않았습니다."
                    _leave_temporary(auth, message=msg)
                except HwarangAuthError as exc:
                    if exc.code == "stale_temporary":
                        challenge["expires_at"] = 0
                    st.error(str(exc))
        if st.button("로그인 화면으로", type="tertiary"):
            _leave_temporary(auth)


def _local_time(value):
    if not value:
        return "—"
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(
        ZoneInfo("Asia/Seoul")).strftime("%Y.%m.%d %H:%M")


def _outcome(row):
    if row["status"] == "pending":
        return "처리 결과 확인 필요"
    if row["status"] == "failed":
        return "실패"
    if row["action_code"] == "temporary":
        if row.get("closed_at"):
            return "사용 종료"
        if row.get("expires_at") and datetime.fromisoformat(row["expires_at"].replace("Z", "+00:00")).timestamp() <= time.time():
            return "만료"
        return _local_time(row.get("expires_at")) + "까지 유효"
    prefix = "주소 변경 · " if row["action_code"] == "email" else ""
    return prefix + {"requested": "메일 발송 요청", "failed": "메일 요청 실패"}.get(
        row.get("mail_status"), "메일 발송 확인 필요")


@st.dialog("계정 복구 이력", width="large")
def _recovery_history(auth, profile):
    st.text(f"{profile['display_name']} · {profile['login_id']}")
    try:
        rows = history(auth, st.session_state.get("hwarang_auth") or {}, profile["id"])
    except HwarangAuthError as exc:
        st.error(str(exc))
        return
    if not rows:
        st.info("아직 계정 복구 이력이 없습니다.")
        return
    st.caption("최근 10건 · 한국 시간")
    for row in rows:
        with st.container(border=True):
            st.write(ACTIONS.get(row["action_code"], "이메일 복구"), " · ", _outcome(row))
            st.text(" · ".join([_local_time(row["created_at"]),
                     (row.get("actor") or {}).get("display_name") or "관리자",
                     REASONS.get(row["reason_code"], "기존 기록"), row["verification_method"]]))


@st.dialog("계정 복구", width="large")
def admin_recovery_dialog(auth, profile, action, request_id):
    uid = profile["id"]
    st.subheader(ACTIONS[action])
    st.text(f"{profile['display_name']} · {profile['login_id']} · {profile.get('organization_name') or '소속 미지정'}")
    if action == "temporary":
        st.info("기존 비밀번호와 로그인 유지가 해제됩니다. 임시 비밀번호는 24시간 동안 유효하며 로그인 후 즉시 변경해야 합니다.")
        st.caption("임시 비밀번호는 다시 볼 수 없습니다. 본인 확인 후 이용자에게 직접 전달해 주세요.")
    elif action == "email":
        st.warning("등록 주소가 즉시 변경됩니다. 이용자 본인이 사용할 수 있는 주소인지 확인해 주세요. 메일 발송이 실패해도 변경된 주소는 유지됩니다.")
    else:
        st.caption("기존 등록 주소로만 요청합니다. 이용자가 메일에서 새 비밀번호를 설정해야 변경됩니다.")
    with st.form("recovery_" + request_id, enter_to_submit=False):
        c1, c2 = st.columns(2)
        method = c1.selectbox("이용자 본인 확인 방법", METHODS, index=None, placeholder="확인한 방법 선택")
        reason = c2.selectbox("처리 사유", list(REASONS), format_func=REASONS.get,
                              index=2 if action == "email" else 0)
        value = confirm = ""
        if action == "temporary":
            st.caption("영문과 숫자를 포함한 8~128자 · 계정마다 다른 값을 사용해 주세요.")
            c1, c2 = st.columns(2)
            value = c1.text_input("임시 비밀번호", type="password", autocomplete="new-password", max_chars=128)
            confirm = c2.text_input("임시 비밀번호 확인", type="password", autocomplete="new-password", max_chars=128)
        elif action == "email":
            c1, c2 = st.columns(2)
            value = c1.text_input("새 복구 이메일", autocomplete="off", max_chars=254)
            confirm = c2.text_input("새 복구 이메일 확인", autocomplete="off", max_chars=254)
        c1, c2 = st.columns(2)
        login = c1.text_input("대상 로그인 아이디 다시 입력", autocomplete="off")
        pwd = c2.text_input("최고관리자 본인 비밀번호", type="password", autocomplete="off")
        submit = st.form_submit_button(ACTIONS[action], type="primary", width="stretch")
    if submit:
        try:
            result = admin_recover(auth, st.session_state.get("hwarang_auth") or {}, uid,
                                   action=action, request_id=request_id, login=login.strip(),
                                   method=method, reason=reason, admin_password=pwd, value=value, confirm=confirm)
        except HwarangAuthError as exc:
            st.error(str(exc))
            return
        st.session_state["hw_recovery_feedback"] = (uid, *result)
        st.rerun()


def render_admin_recovery(auth, actor_id, profile, access):
    """Separate controls: saving unrelated account edits never changes credentials."""
    uid = profile.get("id")
    if not uid or uid == actor_id:
        return
    enabled = bool(profile.get("is_active") and access.get("workspace"))
    st.markdown('<div class="hw-section-head">계정 복구</div>', unsafe_allow_html=True)
    with st.container(horizontal=True, gap="small"):
        for action, label in (("temporary", "임시 비밀번호 설정"), ("resend", "재설정 메일 발송"), ("email", "이메일 복구")):
            if st.button(label, key=f"hw_recover_{uid}_{action}", disabled=not enabled):
                admin_recovery_dialog(auth, profile, action, str(uuid4()))
        if st.button("복구 이력", key=f"hw_recover_history_{uid}", type="tertiary"):
            _recovery_history(auth, profile)
    if not enabled:
        st.caption("WORKSPACE 접근이 허용된 활성 계정만 복구할 수 있습니다.")
    result = st.session_state.pop("hw_recovery_feedback", None)
    if result and result[0] == uid:
        (st.success if result[1] == "success" else st.warning)(result[2])
