"""Shared Supabase authentication for the HWARANG platform.

WORKSPACE is the primary sign-in surface. Other HWARANG apps receive a short-
lived, one-time launch ticket and never receive a password or Supabase secret.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from concurrent.futures import Future
from threading import Lock
import logging
import re
import time
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import requests


_ID_RE = re.compile(r"^[A-Za-z0-9._-]{3,32}$")
_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
_LOGGER = logging.getLogger("hwarang.auth")
_PROFILE_REFRESH_SECONDS = 60
_refresh_lock = Lock()
_refresh_requests = {}



class HwarangAuthError(RuntimeError):
    """User-safe authentication error."""

    def __init__(self, message: str, *, status: int | None = None, code: str = ""):
        super().__init__(message)
        self.status = status
        self.code = code


class TemporaryPasswordRequired(HwarangAuthError):
    """Only the interactive login form can handle this restricted session."""

    def __init__(self, challenge):
        super().__init__("임시 비밀번호로 다시 로그인한 뒤 새 비밀번호를 설정해 주세요.",
                         code="temporary_password_required")
        self.challenge = challenge


@dataclass(frozen=True)
class SupabaseConfig:
    url: str
    publishable_key: str
    secret_key: str

    @classmethod
    def from_mapping(cls, secrets: Any) -> "SupabaseConfig":
        try:
            nested = secrets.get("supabase", {}) if hasattr(secrets, "get") else {}
            url = str(secrets.get("SUPABASE_URL", nested.get("url", ""))).strip()
            publishable = str(
                secrets.get("SUPABASE_PUBLISHABLE_KEY", nested.get("publishable_key", ""))
            ).strip()
            secret = str(secrets.get("SUPABASE_SECRET_KEY", nested.get("secret_key", ""))).strip()
        except (FileNotFoundError, KeyError):
            url = publishable = secret = ""
        if not (url and publishable and secret):
            raise HwarangAuthError("HWARANG 계정 연결 정보가 설정되지 않았습니다.")
        if not url.startswith(("https://", "http://")):
            raise HwarangAuthError("Supabase URL 형식을 확인해 주세요.")
        return cls(url=url.rstrip("/"), publishable_key=publishable, secret_key=secret)


class HwarangAuthService:
    """Server-side client for Supabase Auth, profile data and app handoff."""

    def __init__(self, config: SupabaseConfig, timeout: float = 12.0):
        self.config = config
        self.timeout = timeout
        self.http = requests.Session()

    def _request(
        self,
        method: str,
        path: str,
        *,
        admin: bool = False,
        access_token: str | None = None,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
        prefer: str | None = None,
    ) -> Any:
        key = self.config.secret_key if admin else self.config.publishable_key
        headers = {"apikey": key, "Accept": "application/json"}
        if json is not None:
            headers["Content-Type"] = "application/json"
        if access_token:
            headers["Authorization"] = f"Bearer {access_token}"
        if prefer:
            headers["Prefer"] = prefer
        try:
            response = self.http.request(
                method,
                self.config.url + path,
                headers=headers,
                params=params,
                json=json,
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise HwarangAuthError("계정 서버에 연결하지 못했습니다. 잠시 후 다시 시도해 주세요.", code="transport_error") from exc
        if 200 <= response.status_code < 300:
            if not response.content:
                return None
            try:
                return response.json()
            except ValueError:
                return response.text
        try:
            payload = response.json()
        except ValueError:
            payload = {"message": response.text}
        message = ""
        code = ""
        if isinstance(payload, dict):
            candidate_code = str(payload.get("error_code") or payload.get("code") or "")
            if re.fullmatch(r"[a-zA-Z0-9_]{1,80}", candidate_code):
                code = candidate_code
            message = str(
                payload.get("msg")
                or payload.get("message")
                or payload.get("error_description")
                or payload.get("error")
                or ""
            )
        # Keep infrastructure details in server logs, not in the user-facing UI.
        # Never log request headers/body because they can contain credentials.
        _LOGGER.warning("Supabase request failed: method=%s path=%s status=%s code=%s",
                        method, path, response.status_code, code or "unspecified")
        raise HwarangAuthError(self._friendly_error(response.status_code, message, code),
                              status=response.status_code, code=code)

    @staticmethod
    def _friendly_error(status: int, message: str, code: str = "") -> str:
        low = message.lower()
        auth_messages = {
            "email_address_not_authorized": "메일 발송 서비스 설정을 관리자에게 확인해 주세요. 이메일 형식 오류가 아닙니다.",
            "email_address_invalid": "이메일 주소를 확인해 주세요. 메일 서버에서 사용할 수 없는 주소입니다.",
            "over_email_send_rate_limit": "재설정 메일 요청 한도에 도달했습니다. 잠시 후 다시 요청해 주세요.",
            "over_request_rate_limit": "계정 요청 한도에 도달했습니다. 잠시 후 다시 시도해 주세요.",
            "same_password": "현재와 다른 새 비밀번호를 입력해 주세요.",
            "weak_password": "새 비밀번호가 계정 서버의 보안 기준을 충족하지 않습니다. 더 길고 복잡하게 입력해 주세요.",
            "reauthentication_needed": "다시 로그인한 뒤 비밀번호 변경을 요청해 주세요.",
            "reauthentication_not_valid": "계정 재인증을 확인하지 못했습니다. 다시 로그인해 주세요.",
            "otp_expired": "이미 사용했거나 만료된 링크입니다. 재설정 메일을 다시 요청해 주세요.",
        }
        if code in auth_messages:
            return auth_messages[code]
        if "error sending" in low and "email" in low:
            return "계정 서버가 메일을 발송하지 못했습니다. 관리자가 SMTP 발송 설정과 Auth 로그를 확인해야 합니다."
        if "rule_history_conflict" in low:
            return "다른 접속에서 이 상담 기록이 변경됐습니다. 학습 기록에서 다시 열어 최신 상태를 확인해 주세요."
        if "rule_training_access_denied" in low:
            return "현재 계정에서 이 상담 기록을 이용할 수 없습니다."
        if "invalid_or_expired_launch_ticket" in low:
            return "이미 사용했거나 시간이 지난 연결입니다. WORKSPACE에서 앱 열기 버튼을 다시 눌러 주세요."
        if "invalid login credentials" in low or "invalid_credentials" in low:
            return "아이디 또는 비밀번호를 확인해 주세요."
        if "email" in low and ("already" in low or "registered" in low or "exists" in low):
            return "이미 가입된 이메일입니다. 로그인하거나 다른 이메일을 사용해 주세요."
        if "login_id_already_exists" in low or "duplicate" in low:
            return "이미 사용 중인 아이디입니다."
        if "invalid_join_code" in low or "organization_not_allowed" in low:
            return "가입코드 또는 선택한 소속을 확인해 주세요."
        if "stale_permission" in low:
            return "다른 관리자가 설정을 바꿨습니다. 권한 화면을 다시 열어 확인해 주세요."
        if "super_admin_required" in low:
            return "계정·권한 관리는 최고관리자만 이용할 수 있습니다."
        if "cannot_demote_or_disable_self" in low or "cannot_disable_own_workspace" in low:
            return "현재 최고관리자 계정의 로그인 권한은 해제할 수 없습니다."
        if "last_super_admin_required" in low:
            return "최소 한 명의 활성 최고관리자 계정이 필요합니다."
        if "workspace_access_required" in low:
            return "이 계정은 HWARANG WORKSPACE 이용 권한이 없습니다."
        if "login_context_not_found" in low:
            return "아이디 또는 비밀번호를 확인해 주세요."
        if "invalid_permission_code" in low or "invalid_app_code" in low:
            return "권한 설정 정보를 확인해 주세요."
        if "password" in low and ("weak" in low or "short" in low or "length" in low):
            return "비밀번호가 보안 기준을 충족하지 않습니다. 더 길고 복잡하게 입력해 주세요."
        if status == 401:
            return "계정 인증 연결을 확인해 주세요."
        if status == 403:
            return "계정 서버 접근 권한을 확인해 주세요."
        if status == 404:
            return "계정 서버 설정을 확인해 주세요."
        if status == 429:
            return "요청이 잠시 많습니다. 잠시 후 다시 시도해 주세요."
        if status >= 500:
            return "계정 서버 처리 중 문제가 발생했습니다. 잠시 후 다시 시도해 주세요."
        if any(token in low for token in ("column ", "relation ", "schema ", "permission denied", "pgrst")):
            return "계정 서버 설정을 확인해 주세요."
        return message or "요청을 처리하지 못했습니다. 입력 내용을 확인해 주세요."

    # ---------- profile / organization ----------
    def _profile_by_login_id(self, login_id: str) -> dict[str, Any] | None:
        target = login_id.strip().casefold()
        rows = self._request(
            "GET",
            "/rest/v1/profiles",
            admin=True,
            params={
                "select": (
                    "id,login_id,auth_email,display_name,role,is_active,position_code,"
                    "organization_unit_id"
                ),
                "login_id": f"ilike.{login_id.strip()}",
            },
        )
        if not isinstance(rows, list):
            return None
        return next(
            (row for row in rows if str(row.get("login_id") or "").casefold() == target),
            None,
        )

    def _profile_by_id(self, uid: str) -> dict[str, Any] | None:
        rows = self._request(
            "GET",
            "/rest/v1/profiles",
            admin=True,
            params={
                "select": (
                    "id,login_id,auth_email,display_name,role,is_active,position_code,"
                    "organization_unit_id,position:positions!position_code(display_name),"
                    "org:organization_units!organization_unit_id(name,code)"
                ),
                "id": f"eq.{uid}",
                "limit": "1",
            },
        )
        if not rows:return None
        row = dict(rows[0])
        if 'position' in row:
            row['position_name'] = (row.pop('position') or {}).get('display_name')
        if 'org' in row:
            org = row.pop('org') or {}
            row['organization_name'] = org.get('name')
            row['organization_code'] = org.get('code')
        return row

    @staticmethod
    def _public_profile(profile: dict[str, Any]) -> dict[str, Any]:
        """Strip server-only fields before the profile enters Streamlit session state."""
        result = dict(profile)
        result.pop("auth_email", None)
        return result

    def _enrich_profile(self, profile: dict[str, Any]) -> dict[str, Any]:
        result = self._public_profile(profile)
        position_code = profile.get("position_code")
        org_id = profile.get("organization_unit_id")
        if position_code and "position_name" not in profile:
            rows = self._request(
                "GET",
                "/rest/v1/positions",
                admin=True,
                params={"select": "display_name", "code": f"eq.{position_code}", "limit": "1"},
            )
            result["position_name"] = rows[0]["display_name"] if rows else None
        if org_id and "organization_name" not in profile:
            rows = self._request(
                "GET",
                "/rest/v1/organization_units",
                admin=True,
                params={"select": "name,code,parent_id", "id": f"eq.{org_id}", "limit": "1"},
            )
            if rows:
                result["organization_name"] = rows[0]["name"]
                result["organization_code"] = rows[0]["code"]
        return result

    @staticmethod
    def workspace_permission_role(profile: dict[str, Any]) -> str:
        """Bridge HWARANG Fresh v1 accounts to the current WORKSPACE registry.

        Fresh v1 deliberately removed the legacy ``profiles.workspace_role`` column.
        System administrators receive the WORKSPACE Admin bundle; other users use
        the conservative Basic bundle until feature-level permissions are migrated.
        """
        system_role = str(profile.get("role") or "").strip().lower()
        if system_role in {"super_admin", "admin"}:
            return "Admin"
        return "Basic"

    def app_access_for_user(self, user_id: str) -> dict[str, bool]:
        rows = self._request(
            "GET",
            "/rest/v1/hwarang_app_access",
            admin=True,
            params={"select": "app_code,is_enabled", "user_id": f"eq.{user_id}"},
        )
        result = {"workspace": False, "calculator": False, "academy": False}
        if isinstance(rows, list):
            for row in rows:
                code = str(row.get("app_code") or "")
                if code in result:
                    result[code] = bool(row.get("is_enabled"))
        return result

    def effective_permissions(self, user_id: str) -> set[str]:
        rows = self._request(
            "POST",
            "/rest/v1/rpc/get_hwarang_effective_permissions",
            admin=True,
            json={"p_user_id": user_id},
        )
        if not isinstance(rows, list):
            return set()
        return {
            str(row.get("permission_code") or "")
            for row in rows
            if isinstance(row, dict) and row.get("permission_code")
        }

    def authorization_for_user(self, user_id: str) -> dict[str, Any]:
        return {
            "app_access": self.app_access_for_user(user_id),
            "feature_permissions": sorted(self.effective_permissions(user_id)),
        }

    def _assert_credential_current(self, identity: dict[str, Any]) -> None:
        profile = identity.get("profile") or {}
        uid = str(profile.get("id") or "")
        rows = self._request("GET", "/rest/v1/hwarang_account_security", admin=True,
                             params={"user_id": "eq." + uid, "select": "credentials_changed_at", "limit": "1"})
        if rows:
            self._check_change_time(identity, rows[0]["credentials_changed_at"])

    @staticmethod
    def _check_change_time(identity, timestamp):
        issued = float(identity.get("authenticated_at") or identity.get("profile_checked_at") or identity.get("identity_checked_at") or 0)
        try:
            changed = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00")).timestamp()
        except (TypeError, ValueError) as exc:
            raise HwarangAuthError("계정 변경 시점을 확인하지 못했습니다. 다시 로그인해 주세요.") from exc
        if issued < changed:
            raise HwarangAuthError("비밀번호 또는 이메일이 변경되었습니다. WORKSPACE에서 다시 로그인해 주세요.")

    def refresh_launch_identity(
        self, identity: dict[str, Any], target_app: str, *, max_age_seconds: int = 60
    ) -> dict[str, Any]:
        updated = dict(identity or {})
        profile = updated.get("profile") if isinstance(updated.get("profile"), dict) else {}
        user_id = str(profile.get("id") or "")
        if not user_id:
            raise HwarangAuthError("로그인 정보를 확인할 수 없습니다. WORKSPACE에서 다시 열어 주세요.")
        now = int(time.time())
        if now - int(updated.get("identity_checked_at") or 0) < max_age_seconds:
            return updated
        self._assert_credential_current(updated)
        latest = self._profile_by_id(user_id)
        if not latest or not latest.get("is_active"):
            raise HwarangAuthError("사용할 수 없는 계정입니다. WORKSPACE에서 다시 로그인해 주세요.")
        authorization = self.authorization_for_user(user_id)
        if not authorization["app_access"].get(target_app, False):
            raise HwarangAuthError("이 계정은 해당 HWARANG 앱 이용 권한이 없습니다.")
        updated["profile"] = self._enrich_profile(latest)
        updated.update(authorization)
        updated["identity_checked_at"] = now
        return updated

    def _require_super_admin(self, actor_user_id: str) -> dict[str, Any]:
        actor = self._profile_by_id(actor_user_id)
        if not actor or not actor.get("is_active") or actor.get("role") != "super_admin":
            raise HwarangAuthError("계정·권한 관리는 최고관리자만 이용할 수 있습니다.")
        return actor

    def admin_list_users(self, actor_user_id: str) -> list[dict[str, Any]]:
        self._require_super_admin(actor_user_id)
        rows = self._request(
            "GET", "/rest/v1/profiles_admin_view", admin=True,
            params={"select": "*", "order": "display_name.asc.nullslast,login_id.asc"},
        )
        return rows if isinstance(rows, list) else []

    def admin_reference_data(self, actor_user_id: str) -> dict[str, list[dict[str, Any]]]:
        self._require_super_admin(actor_user_id)
        positions = self._request(
            "GET", "/rest/v1/positions", admin=True,
            params={"select": "code,display_name,rank_order,is_active", "order": "rank_order.desc"},
        )
        organizations = self._request(
            "GET", "/rest/v1/organization_units", admin=True,
            params={"select": "id,code,name,unit_type,parent_id,is_active,sort_order", "order": "sort_order.asc,name.asc"},
        )
        permissions = self._request(
            "GET", "/rest/v1/hwarang_permissions", admin=True,
            params={"select": "permission_code,app_code,group_label,display_name,description,sort_order,default_granted,is_active", "is_active": "eq.true", "order": "sort_order.asc"},
        )
        return {
            "positions": positions if isinstance(positions, list) else [],
            "organizations": organizations if isinstance(organizations, list) else [],
            "permissions": permissions if isinstance(permissions, list) else [],
        }

    def admin_user_snapshot(self, actor_user_id: str, target_user_id: str) -> dict[str, Any]:
        self._require_super_admin(actor_user_id)
        profile = self._profile_by_id(target_user_id)
        if not profile:
            raise HwarangAuthError("사용자 정보를 찾을 수 없습니다.")
        authz = self.authorization_for_user(target_user_id)
        return {"profile": self._enrich_profile(profile), **authz}

    def admin_apply_user_changes(
        self, *, actor_user_id: str, target_user_id: str, display_name: str, role: str,
        is_active: bool, organization_unit_id: str | None, position_code: str,
        app_access: dict[str, bool], permissions: dict[str, bool],
        team_leader: str | None = None, deputy_manager: str | None = None,
    ) -> dict[str, Any]:
        self._require_super_admin(actor_user_id)
        from modules.shared.organization_picker import valid_affiliation
        units = self._request("GET", "/rest/v1/organization_units", admin=True,
                              params={"select": "id,code,name,unit_type,parent_id,is_active"})
        if not valid_affiliation(position_code, organization_unit_id, units):
            raise HwarangAuthError("직책에 맞는 소속을 선택해 주세요. 총괄대표는 화랑, 본부장은 본부, 구성원은 직할·지점에 소속됩니다.")
        self._request(
            "POST",
            "/rest/v1/rpc/admin_apply_hwarang_user_with_managers",
            admin=True,
            json={
                "p_actor_user_id": actor_user_id,
                "p_target_user_id": target_user_id,
                "p_display_name": display_name.strip(),
                "p_role": role,
                "p_is_active": bool(is_active),
                "p_organization_unit_id": organization_unit_id,
                "p_position_code": position_code,
                "p_team_leader": team_leader,
                "p_deputy_manager": deputy_manager,
                "p_app_access": app_access,
                "p_permissions": permissions,
            },
        )
        return self.admin_user_snapshot(actor_user_id, target_user_id)

    def admin_audit_log(self, actor_user_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
        self._require_super_admin(actor_user_id)
        rows = self._request(
            "GET", "/rest/v1/hwarang_admin_audit_log", admin=True,
            params={
                "select": "id,actor_user_id,target_user_id,action,details,created_at",
                "order": "created_at.desc",
                "limit": str(max(1, min(int(limit), 200))),
            },
        )
        return rows if isinstance(rows, list) else []

    def login_id_available(self, login_id: str) -> bool:
        login_id = login_id.strip()
        if not _ID_RE.fullmatch(login_id):
            return False
        return self._profile_by_login_id(login_id) is None

    def joinable_branches(self, join_code: str) -> list[dict[str, str]]:
        code = join_code.strip()
        if not code:
            return []
        rows = self._request(
            "POST",
            "/rest/v1/rpc/get_joinable_branches",
            admin=False,
            json={"p_code": code},
        )
        if not isinstance(rows, list):
            return []
        return [
            {
                "code": str(row.get("organization_code", "")),
                "name": str(row.get("organization_name", "")),
                "parent": str(row.get("parent_name", "")),
            }
            for row in rows
            if row.get("organization_code") and row.get("organization_name")
        ]

    def signup_affiliations(self, join_code):
        rows = self._request("POST", "/rest/v1/rpc/signup_affiliation_options", admin=True,
                             json={"p_code": join_code.strip()})
        return rows if isinstance(rows, list) else []

    def signup_managers(self, join_code, organization_code, position_code):
        rows = self._request("POST", "/rest/v1/rpc/signup_manager_candidates", admin=True,
            json={"p_code": join_code.strip(), "p_organization_code": organization_code,
                  "p_position_code": position_code})
        return rows if isinstance(rows, list) else []

    def my_reporting_managers(self, state):
        return self._request("POST", "/rest/v1/rpc/get_reporting_managers",
                             access_token=state["access_token"], json={}) or {}

    def save_my_reporting_managers(self, state, *, team_leader=None, deputy_manager=None):
        return self._request("POST", "/rest/v1/rpc/set_reporting_managers",
            access_token=state["access_token"],
            json={"p_team_leader": team_leader, "p_deputy_manager": deputy_manager})

    # ---------- authentication ----------
    def _auth_user_by_id(self, uid: str) -> dict[str, Any]:
        data = self._request("GET", f"/auth/v1/admin/users/{uid}", admin=True)
        if isinstance(data, dict) and isinstance(data.get("user"), dict):
            return data["user"]
        return data if isinstance(data, dict) else {}

    def _login_bootstrap(self, login_id: str) -> dict[str, Any] | None:
        """Fetch only what is needed before Supabase password verification."""
        data = self._request(
            "POST",
            "/rest/v1/rpc/hwarang_login_with_recovery",
            admin=True,
            json={"p_login_id": login_id.strip()},
        )
        if isinstance(data, list) and data and isinstance(data[0], dict):
            return dict(data[0])
        if isinstance(data, dict):
            return dict(data)
        return None

    def _complete_workspace_login(self, user_id: str) -> dict[str, Any]:
        """Create LOGIN_SUCCESS telemetry and return all login context in one RPC."""
        data = self._request(
            "POST",
            "/rest/v1/rpc/complete_hwarang_workspace_login",
            admin=True,
            json={"p_user_id": user_id},
        )
        row: dict[str, Any] | None = None
        if isinstance(data, list) and data and isinstance(data[0], dict):
            row = dict(data[0])
        elif isinstance(data, dict):
            row = dict(data)
        if not row:
            raise HwarangAuthError("로그인 정보를 확인하지 못했습니다.")

        raw_access = row.get("app_access")
        app_access = dict(raw_access) if isinstance(raw_access, dict) else {}
        normalized_access = {
            "workspace": bool(app_access.get("workspace")),
            "calculator": bool(app_access.get("calculator")),
            "academy": bool(app_access.get("academy")),
        }
        if not normalized_access["workspace"]:
            raise HwarangAuthError("이 계정은 HWARANG WORKSPACE 이용 권한이 없습니다.")

        raw_permissions = row.get("feature_permissions")
        feature_permissions = [
            str(code)
            for code in (raw_permissions if isinstance(raw_permissions, list) else [])
            if str(code or "").strip()
        ]

        profile = {
            "id": str(row.get("user_id") or user_id),
            "login_id": str(row.get("login_id") or ""),
            "display_name": str(row.get("display_name") or ""),
            "role": str(row.get("role") or "user"),
            "is_active": bool(row.get("is_active")),
            "position_code": row.get("position_code"),
            "position_name": row.get("position_name"),
            "organization_unit_id": row.get("organization_unit_id"),
            "organization_name": row.get("organization_name"),
            "organization_code": row.get("organization_code"),
        }

        return {
            "platform_session_id": str(row.get("platform_session_id") or ""),
            "profile": profile,
            "app_access": normalized_access,
            "feature_permissions": sorted(set(feature_permissions)),
        }

    def _workspace_context(self, user_id: str, *, recheck=None) -> dict[str, Any] | None:
        """Keep token revocation, profile and grants in the same DB snapshot."""
        rpc = "workspace_checked_context" if recheck is not None else "get_hwarang_workspace_context"
        try:
            data = self._request("POST", "/rest/v1/rpc/" + rpc, admin=True, json={"p_user_id": user_id})
        except HwarangAuthError as exc:
            if recheck is not None and exc.status == 404 and exc.code == "PGRST202":
                # A node with a stale schema cache must still check credentials.
                self._assert_credential_current(recheck)
                return self._workspace_context(user_id)
            if recheck is None and str(exc) == "계정 서버 설정을 확인해 주세요.":
                return None
            raise
        if recheck is not None:
            if (not isinstance(data, dict) or data.get("user_id") != user_id
                    or "credentials_changed_at" not in data):
                raise HwarangAuthError("계정 정보를 확인할 수 없습니다. 다시 로그인해 주세요.")
            if data["credentials_changed_at"] is not None:
                self._check_change_time(recheck, data["credentials_changed_at"])
        row = None
        if isinstance(data, list) and data and isinstance(data[0], dict): row = dict(data[0])
        elif isinstance(data, dict): row = dict(data)
        if not row: return None
        raw_access = row.get("app_access")
        app_access = dict(raw_access) if isinstance(raw_access, dict) else {}
        normalized_access = {code: bool(app_access.get(code)) for code in ("workspace", "calculator", "academy")}
        raw_permissions = row.get("feature_permissions")
        permissions = [str(code) for code in (raw_permissions if isinstance(raw_permissions, list) else []) if str(code or "").strip()]
        return {
            "profile": {
                "id": str(row.get("user_id") or user_id), "login_id": str(row.get("login_id") or ""),
                "display_name": str(row.get("display_name") or ""), "role": str(row.get("role") or "user"),
                "is_active": bool(row.get("is_active")), "position_code": row.get("position_code"),
                "position_name": row.get("position_name"), "organization_unit_id": row.get("organization_unit_id"),
                "organization_name": row.get("organization_name"), "organization_code": row.get("organization_code"),
            },
            "app_access": normalized_access, "feature_permissions": sorted(set(permissions)),
        }

    def _legacy_sign_in(self, login_id: str, password: str) -> dict[str, Any]:
        """Compatibility path used only when migration 12 is not yet available."""
        profile = self._profile_by_login_id(login_id)
        if not profile or not profile.get("is_active"):
            raise HwarangAuthError("아이디 또는 비밀번호를 확인해 주세요.")

        email = str(profile.get("auth_email") or "").strip()
        if not email:
            auth_user = self._auth_user_by_id(str(profile["id"]))
            email = str(auth_user.get("email") or "").strip()
        if not email:
            raise HwarangAuthError("계정 인증정보를 확인할 수 없습니다. 관리자에게 문의해 주세요.")

        token = self._request(
            "POST",
            "/auth/v1/token",
            admin=False,
            params={"grant_type": "password"},
            json={"email": email, "password": password},
        )
        if not isinstance(token, dict) or not token.get("access_token"):
            raise HwarangAuthError("로그인 정보를 확인하지 못했습니다.")

        user_id = str(profile["id"])
        if (token.get("user") or {}).get("id") != user_id:
            raise HwarangAuthError("로그인 정보를 확인하지 못했습니다.")
        authorization = self.authorization_for_user(user_id)
        if not authorization["app_access"].get("workspace", False):
            raise HwarangAuthError("이 계정은 HWARANG WORKSPACE 이용 권한이 없습니다.")

        # Preserve the legacy operational timestamp semantics when the
        # compatibility path is used. The normal fast path does not call this.
        self._mark_login(user_id)

        expires_in = int(token.get("expires_in") or 3600)
        return {
            "access_token": token["access_token"],
            "refresh_token": token.get("refresh_token", ""),
            "expires_at": int(token.get("expires_at") or (time.time() + expires_in)),
            "profile_checked_at": int(time.time()),
            "authenticated_at": time.time(),
            "profile": self._enrich_profile(profile),
            "login_fast_path": False,
            **authorization,
        }

    def _mark_login(self, uid: str) -> None:
        """Best-effort operational metadata update; never block a valid login."""
        try:
            self._request(
                "PATCH",
                "/rest/v1/profiles",
                admin=True,
                params={"id": f"eq.{uid}"},
                json={"last_login_at": datetime.now(timezone.utc).isoformat()},
                prefer="return=minimal",
            )
        except HwarangAuthError:
            # The optimization migration may not be installed yet. Authentication
            # itself is more important than this optional management timestamp.
            _LOGGER.info("Could not update last_login_at for user %s", uid)

    def sign_in(self, login_id: str, password: str) -> dict[str, Any]:
        """Fast-path WORKSPACE sign-in with three sequential network requests."""
        login_id = login_id.strip()
        if not login_id or not password:
            raise HwarangAuthError("아이디와 비밀번호를 입력해 주세요.")

        started = time.perf_counter()

        try:
            bootstrap = self._login_bootstrap(login_id)
        except HwarangAuthError as exc:
            # Safe deployment order: if migration 12 has not reached the DB yet,
            # keep login working through the older path.
            if str(exc) != "계정 서버 설정을 확인해 주세요.":
                raise
            _LOGGER.info("HWARANG login fast path unavailable; using compatibility path")
            return self._legacy_sign_in(login_id, password)

        bootstrap_ms = (time.perf_counter() - started) * 1000.0

        if not bootstrap:
            # Compatibility with a database that has not received migration 12
            # or an older test double that does not implement the new RPC.
            return self._legacy_sign_in(login_id, password)
        if not bootstrap.get("is_active"):
            raise HwarangAuthError("아이디 또는 비밀번호를 확인해 주세요.")

        if bootstrap.get("temporary_key") or bootstrap.get("temporary_until"):
            from .account_recovery import start_change
            start_change(self, bootstrap, login_id, password)
            raise HwarangAuthError("비밀번호를 다시 확인해 주세요.")

        user_id = str(bootstrap.get("user_id") or "").strip()
        email = str(bootstrap.get("auth_email") or "").strip()
        if not user_id:
            raise HwarangAuthError("계정 인증정보를 확인할 수 없습니다. 관리자에게 문의해 주세요.")
        if not email:
            # Legacy rows created before auth_email mirroring can still sign in
            # through the compatibility path. Current accounts stay on fast path.
            return self._legacy_sign_in(login_id, password)

        auth_started = time.perf_counter()
        token = self._request(
            "POST",
            "/auth/v1/token",
            admin=False,
            params={"grant_type": "password"},
            json={"email": email, "password": password},
        )
        auth_ms = (time.perf_counter() - auth_started) * 1000.0

        if not isinstance(token, dict) or not token.get("access_token"):
            raise HwarangAuthError("로그인 정보를 확인하지 못했습니다.")

        token_user = token.get("user") if isinstance(token.get("user"), dict) else {}
        authenticated_user_id = str(token_user.get("id") or "").strip()
        if authenticated_user_id != user_id:
            _LOGGER.warning("HWARANG login identity mismatch after password verification")
            raise HwarangAuthError("로그인 정보를 확인하지 못했습니다.")

        complete_started = time.perf_counter()
        context = self._complete_workspace_login(user_id)
        complete_ms = (time.perf_counter() - complete_started) * 1000.0

        expires_in = int(token.get("expires_in") or 3600)
        now = int(time.time())
        total_ms = (time.perf_counter() - started) * 1000.0

        # Latency only; no login id/email/password is written to logs.
        _LOGGER.info(
            "HWARANG login fast-path latency_ms bootstrap=%.1f auth=%.1f complete=%.1f total=%.1f",
            bootstrap_ms,
            auth_ms,
            complete_ms,
            total_ms,
        )

        return {
            "access_token": token["access_token"],
            "refresh_token": token.get("refresh_token", ""),
            "expires_at": int(token.get("expires_at") or (time.time() + expires_in)),
            "profile_checked_at": now,
            "authenticated_at": time.time(),
            "login_fast_path": True,
            **context,
        }


    def _refresh_token_once(self, token):
        key = (self.config.url, token)
        with _refresh_lock:
            pending = _refresh_requests.get(key)
            leader = pending is None
            if leader:
                pending = _refresh_requests[key] = Future()
        if not leader:
            return pending.result()
        try:
            response = self._request("POST", "/auth/v1/token", admin=False,
                                     params={"grant_type": "refresh_token"}, json={"refresh_token": token})
            pending.set_result(response)
            return response
        except BaseException as exc:
            pending.set_exception(exc)
            raise
        finally:
            with _refresh_lock:
                _refresh_requests.pop(key, None)

    def refresh(self, auth_state: dict[str, Any]) -> dict[str, Any]:
        """Refresh the Auth token and periodically revalidate account access.

        Profile revalidation lets role, organization and active-state changes
        take effect without requiring a server restart while avoiding a DB call
        on every Streamlit rerun.
        """
        updated = dict(auth_state)
        now = int(time.time())
        refresh_token = str(updated.get("refresh_token") or "")

        if refresh_token and int(updated.get("expires_at") or 0) <= now + 120:
            token = self._refresh_token_once(refresh_token)
            if not isinstance(token, dict) or not token.get("access_token"):
                raise HwarangAuthError("로그인 시간이 만료되었습니다. 다시 로그인해 주세요.")
            updated.update(
                access_token=token["access_token"],
                refresh_token=token.get("refresh_token") or refresh_token,
                expires_at=int(
                    token.get("expires_at")
                    or (time.time() + int(token.get("expires_in") or 3600))
                ),
            )

        last_check = int(updated.get("profile_checked_at") or 0)
        profile = updated.get("profile") if isinstance(updated.get("profile"), dict) else {}
        uid = str(profile.get("id") or "")
        if uid and now - last_check >= _PROFILE_REFRESH_SECONDS:
            context = self._workspace_context(uid, recheck=updated)
            if context is not None:
                latest_profile = context["profile"]
                authorization = {"app_access": context["app_access"], "feature_permissions": context["feature_permissions"]}
            else:
                latest = self._profile_by_id(uid)
                if not latest or not latest.get("is_active"):
                    raise HwarangAuthError("사용할 수 없는 계정입니다. 관리자에게 문의해 주세요.")
                latest_profile = self._enrich_profile(latest)
                authorization = self.authorization_for_user(uid)
            if not latest_profile or not latest_profile.get("is_active"):
                raise HwarangAuthError("사용할 수 없는 계정입니다. 관리자에게 문의해 주세요.")
            if not authorization["app_access"].get("workspace", False):
                raise HwarangAuthError("이 계정은 HWARANG WORKSPACE 이용 권한이 없습니다.")
            updated["profile"] = latest_profile
            updated.update(authorization)
            updated["profile_checked_at"] = now

        return updated

    def sign_up(
        self,
        *,
        login_id: str,
        password: str,
        display_name: str,
        email: str,
        join_code: str,
        organization_code: str,
        position_code: str = "fp",
        team_leader: str | None = None,
        deputy_manager: str | None = None,
    ) -> dict[str, Any]:
        login_id = login_id.strip()
        display_name = display_name.strip()
        email = email.strip().lower()
        join_code = join_code.strip()
        organization_code = organization_code.strip()
        if not _ID_RE.fullmatch(login_id):
            raise HwarangAuthError("아이디는 영문·숫자·점·밑줄·하이픈으로 3~32자까지 사용할 수 있습니다.")
        if not (1 <= len(display_name) <= 60):
            raise HwarangAuthError("이름을 입력해 주세요.")
        if not _EMAIL_RE.fullmatch(email):
            raise HwarangAuthError("이메일 주소를 확인해 주세요.")
        if len(password) < 8 or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
            raise HwarangAuthError("비밀번호는 8자 이상이며 영문과 숫자를 포함해 주세요.")
        if not self.login_id_available(login_id):
            raise HwarangAuthError("이미 사용 중인 아이디입니다.")
        from .self_affiliation import SIGNUP_POSITIONS, eligible_units
        if position_code not in SIGNUP_POSITIONS:
            raise HwarangAuthError("가입할 수 없는 직책입니다.")
        branches = eligible_units(self.signup_affiliations(join_code), position_code)
        if not branches:
            raise HwarangAuthError("가입코드를 확인해 주세요.")
        if organization_code not in {b["organization_code"] for b in branches}:
            raise HwarangAuthError("가입코드로 선택할 수 없는 소속입니다.")
        self._request(
            "POST",
            "/auth/v1/admin/users",
            admin=True,
            json={
                "email": email,
                "password": password,
                "email_confirm": True,
                "user_metadata": {
                    "signup_mode": "hwarang_self_signup",
                    "login_id": login_id,
                    "display_name": display_name,
                    "organization_code": organization_code,
                    "join_code": join_code,
                    "position_code": position_code,
                    "team_leader": team_leader,
                    "deputy_manager": deputy_manager,
                },
            },
        )
        return self.sign_in(login_id, password)

    def sign_out(self, auth_state: dict[str, Any] | None) -> None:
        if not auth_state:
            return
        token = str(auth_state.get("access_token") or "")
        if not token:
            return
        try:
            self._request("POST", "/auth/v1/logout", access_token=token, params={"scope":"local"})
        except HwarangAuthError:
            pass

    # ---------- one-time cross-app launch ----------
    def create_launch_ticket(
        self,
        *,
        user_id: str,
        target_app: str,
        target_url: str,
        ttl_seconds: int = 60,
    ) -> str:
        """Issue a one-time launch ticket through the Fresh-v1 database RPC.

        The database owns the TTL (60 seconds). ``ttl_seconds`` is retained only
        for compatibility with existing callers and is intentionally ignored.
        """
        if not target_url.startswith(("https://", "http://")):
            raise HwarangAuthError("연결할 앱 주소가 설정되지 않았습니다.")

        target_app = target_app.strip().lower()
        if target_app not in {"academy", "calculator", "workspace"}:
            raise HwarangAuthError("지원하지 않는 연결 대상입니다.")

        data = self._request(
            "POST",
            "/rest/v1/rpc/issue_hwarang_app_launch_ticket",
            admin=True,
            json={
                "p_user_id": user_id,
                "p_target_app": target_app,
            },
        )

        raw_token = ""
        if isinstance(data, str):
            raw_token = data.strip()
        elif isinstance(data, dict):
            raw_token = str(
                data.get("issue_hwarang_app_launch_ticket")
                or data.get("ticket")
                or data.get("token")
                or ""
            ).strip()
        elif isinstance(data, list) and data:
            first = data[0]
            if isinstance(first, str):
                raw_token = first.strip()
            elif isinstance(first, dict):
                raw_token = str(
                    first.get("issue_hwarang_app_launch_ticket")
                    or first.get("ticket")
                    or first.get("token")
                    or ""
                ).strip()

        if not raw_token:
            raise HwarangAuthError("앱 연결용 인증정보를 발급하지 못했습니다.")

        parts = urlsplit(target_url)
        query = dict(parse_qsl(parts.query, keep_blank_values=True))
        query["launch"] = raw_token
        return urlunsplit(
            (parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment)
        )

    def consume_launch_ticket(self, raw_token: str, target_app: str) -> dict[str, Any]:
        raw_token = raw_token.strip()
        target_app = target_app.strip().lower()

        if not raw_token:
            raise HwarangAuthError("연결 정보가 없습니다.")

        data = self._request(
            "POST",
            "/rest/v1/rpc/consume_hwarang_app_launch_ticket",
            admin=True,
            json={
                "p_ticket": raw_token,
                "p_target_app": target_app,
            },
        )

        user_id = ""
        if isinstance(data, str):
            user_id = data.strip()
        elif isinstance(data, dict):
            user_id = str(
                data.get("consume_hwarang_app_launch_ticket")
                or data.get("user_id")
                or ""
            ).strip()
        elif isinstance(data, list) and data:
            first = data[0]
            if isinstance(first, str):
                user_id = first.strip()
            elif isinstance(first, dict):
                user_id = str(
                    first.get("consume_hwarang_app_launch_ticket")
                    or first.get("user_id")
                    or ""
                ).strip()

        if not user_id:
            raise HwarangAuthError(
                "연결 시간이 만료되었거나 이미 사용된 접근입니다. WORKSPACE에서 다시 열어 주세요."
            )

        context = self._workspace_context(user_id) if target_app == "workspace" else None
        profile = context["profile"] if context is not None else self._profile_by_id(user_id)
        if not profile or not profile.get("is_active"):
            raise HwarangAuthError("사용할 수 없는 계정입니다.")
        authorization = (
            {key: context[key] for key in ("app_access", "feature_permissions")}
            if context is not None else self.authorization_for_user(user_id)
        )
        if not authorization["app_access"].get(target_app, False):
            raise HwarangAuthError("이 계정은 해당 HWARANG 앱 이용 권한이 없습니다.")

        return {
            "profile": profile if context is not None else self._enrich_profile(profile),
            "launch_authenticated": True,
            "identity_checked_at": int(time.time()),
            "authenticated_at": time.time(),
            **authorization,
        }
