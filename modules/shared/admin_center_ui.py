"""Super-admin account, authorization and operational views."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import html
import time
from typing import Any
from zoneinfo import ZoneInfo

import streamlit as st
from modules.shared.refresh import refresh_current

from modules.shared.hwarang_auth import HwarangAuthError, HwarangAuthService


_KST = ZoneInfo("Asia/Seoul")
_ROLE_LABELS = {
    "user": "일반 사용자",
    "admin": "관리자",
    "super_admin": "최고관리자",
}
_APP_LABELS = {
    "workspace": "WORKSPACE",
    "calculator": "CALCULATOR",
    "academy": "보험시험 CBT",
}
_UNIT_LABELS = {
    "root": "전체",
    "head_unit": "본부/직할",
    "branch": "지점/직할",
    "team": "팀",
}
_MENU = (
    ("요약", (("dashboard", "운영 현황", "space_dashboard"),)),
    ("사용자 관리", (("accounts", "계정 · 조직", "group"), ("access", "기능 권한", "tune"))),
    ("서비스 관리", (("operations", "운영 점검", "monitor_heart"),
                   ("briefing_switch", "브리핑 생성 설정", "newspaper"),
                   ("changes", "관리 변경 이력", "history"))),
)
_PAGE_LABELS = {k: title for _, group in _MENU for k, title, _ in group}
_PAGE_SUBTITLES = {
    "dashboard": "계정 현황과 최근 로그인 기록을 확인하세요.",
    "accounts": "소속과 직책, 보고 관계, 계정 상태와 비밀번호 복구를 관리합니다.",
    "access": "23개 메뉴의 권한을 한눈에 확인하고 조직별로 변경합니다. 앱 접근과 게시 권한은 개인별 설정에서 관리합니다.",
    "operations": "서비스 상태를 확인하고 점검 기록과 조치 요청을 정리합니다.",
    "briefing_switch": "자동 생성 여부를 설정합니다. 개인별 게시 권한은 기능 권한에서 관리합니다.",
    "changes": "최근 관리자 변경 기록을 최대 200건까지 표시합니다.",
}

_EVENT_LABELS = {
    "LOGIN_SUCCESS": "WORKSPACE 로그인",
    "LOGOUT": "로그아웃",
    "APP_OPENED": "기능 열기",
    "FEATURE_OPENED": "기능 열기",
    "FEATURE_EXECUTED": "기능 실행",
    "ADMIN_CENTER_OPENED": "관리자 센터 열기",
    "PDF_GENERATED": "PDF 생성",
    "EXCEL_GENERATED": "Excel 생성",
    "FILE_DOWNLOADED": "파일 다운로드",
    "CASE_CREATED": "ACADEMY 고객 Case 생성",
    "SIMULATION_STARTED": "상담 훈련 시작",
    "SIMULATION_COMPLETED": "상담 훈련 완료",
    "ASSESSMENT_GENERATED": "AI 평가 생성",
    "AI_REQUEST_BLOCKED": "AI 요청 차단",
    "ERROR_OCCURRED": "오류 발생",
}
_ADMIN_ACTION_LABELS = {
    "account_permissions_updated": "계정·권한 변경",
    "ai_runtime_updated": "AI 운영 설정 변경",
    "ai_model_policy_updated": "AI 모델 정책 변경",
    "credit_policy_updated": "크레딧 정책 변경",
    "purchased_credit_grant": "구매/추가 크레딧 지급",
    "purchased_credit_revoke": "구매/추가 크레딧 회수",
    "purchased_credit_reset": "구매/추가 크레딧 재설정",
    "bulk_purchased_credit_grant": "구매/추가 크레딧 일괄 지급",
    "bulk_purchased_credit_adjustment": "훈련 크레딧 일괄 조정",
    "bulk_voice_adjustment": "Voice 일괄 조정",
    "voice_minutes_grant": "Voice 이용량 지급",
    "voice_minutes_revoke": "Voice 이용량 회수",
    "voice_minutes_reset": "Voice 이용량 재설정",
}


# ---------------------------------------------------------------------------
# Common helpers
# ---------------------------------------------------------------------------
def _require_actor(auth: HwarangAuthService) -> tuple[str, dict[str, Any]]:
    viewer = st.session_state.get("login_profile") or {}
    actor_id = str(viewer.get("id") or "")
    if viewer.get("role") != "super_admin" or not actor_id:
        raise HwarangAuthError("관리자 센터는 최고관리자만 이용할 수 있습니다.")
    auth._require_super_admin(actor_id)
    return actor_id, viewer


def _safe_rows(
    auth: HwarangAuthService,
    path: str,
    *,
    params: dict[str, Any],
) -> list[dict[str, Any]]:
    rows = auth._request("GET", path, admin=True, params=params)
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise HwarangAuthError("조회 결과를 확인하지 못했습니다. 다시 조회해 주세요.")
    return rows


_ADMIN_READ_CACHE_KEY = "hw_admin_read_cache_v1"


def _cached_admin_read(cache_key: str, ttl_seconds: int, loader):
    """Cache short-lived admin read results within the current Streamlit session."""
    actor = str((st.session_state.get("login_profile") or {}).get("id") or "")
    if st.session_state.get("hw_admin_read_cache_owner") != actor:
        st.session_state.pop(_ADMIN_READ_CACHE_KEY, None)
        st.session_state["hw_admin_read_cache_owner"] = actor
    cache = st.session_state.get(_ADMIN_READ_CACHE_KEY)
    if not isinstance(cache, dict):
        cache = {}
        st.session_state[_ADMIN_READ_CACHE_KEY] = cache

    now = time.time()
    entry = cache.get(str(cache_key))
    if isinstance(entry, dict):
        age = now - float(entry.get("at") or 0)
        if age >= 0 and age < max(0, int(ttl_seconds)):
            return entry.get("data")

    data = loader()
    if data is not None:
        cache[str(cache_key)] = {"at": now, "data": data}
        while len(cache) > 32:
            cache.pop(next(iter(cache)))
    return data


def _clear_admin_read_cache(prefix: str | None = None) -> None:
    """Invalidate admin read cache after a state-changing administrator action."""
    if prefix is None:
        st.session_state.pop(_ADMIN_READ_CACHE_KEY, None)
        return
    cache = st.session_state.get(_ADMIN_READ_CACHE_KEY)
    if not isinstance(cache, dict):
        return
    prefix = str(prefix)
    for key in list(cache):
        if str(key).startswith(prefix):
            cache.pop(key, None)


def _fmt_dt(value: Any) -> str:
    if not value:
        return "-"
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(_KST).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return str(value)[:16].replace("T", " ")


def _fmt_relative(value: Any) -> str:
    if not value:
        return "-"
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        diff = datetime.now(timezone.utc) - dt.astimezone(timezone.utc)
        seconds = max(0, int(diff.total_seconds()))
        if seconds < 60:
            return "방금 전"
        if seconds < 3600:
            return f"{seconds // 60}분 전"
        if seconds < 86400:
            return f"{seconds // 3600}시간 전"
        if seconds < 86400 * 7:
            return f"{seconds // 86400}일 전"
        return _fmt_dt(value)
    except Exception:
        return _fmt_dt(value)


def _active_recent(value: Any, minutes: int = 10) -> bool:
    if not value:
        return False
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return (
            datetime.now(timezone.utc) - dt.astimezone(timezone.utc)
        ).total_seconds() <= minutes * 60
    except Exception:
        return False

def _logged_in_today(value: Any) -> bool:
    if not value: return False
    try:
        dt=datetime.fromisoformat(str(value).replace("Z","+00:00"))
        if dt.tzinfo is None: dt=dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(_KST).date()==datetime.now(_KST).date()
    except Exception: return False


def _day_start_utc_iso() -> str:
    now = datetime.now(_KST)
    return now.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc).isoformat()


def _month_start_utc_iso() -> str:
    now = datetime.now(_KST)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc).isoformat()


def _last_24h_utc_iso() -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()


def _inject_css() -> None:
    st.markdown(
        """
        <style>
        .hw-admin-kicker{font-size:11px;font-weight:850;letter-spacing:.12em;color:#7890a8;margin-bottom:7px}
        .hw-admin-title{font-size:30px;font-weight:900;letter-spacing:-.045em;color:#15334f;line-height:1.15}
        .hw-admin-subtitle{margin-top:7px;color:#718397;font-size:13px;line-height:1.65}
        .hw-admin-time{font-size:11px;color:#8a9aab;text-align:right;padding-top:7px}
        .hw-admin-card{border:1px solid #e2e9f0;border-radius:15px;background:#fff;padding:16px 17px;box-shadow:0 4px 18px rgba(29,61,91,.035)}
        .hw-admin-card-title{font-size:12px;font-weight:850;color:#60768a;margin-bottom:8px}
        .hw-admin-card-value{font-size:25px;font-weight:900;letter-spacing:-.035em;color:#183750}
        .hw-admin-card-note{margin-top:4px;font-size:11px;color:#8797a7}
        .hw-status-row{display:flex;align-items:center;justify-content:space-between;gap:14px;padding:8px 0;border-bottom:1px solid #eef3f7;font-size:12px}
        .hw-status-row:last-child{border-bottom:0}
        .hw-status-label{font-weight:750;color:#415c74}
        .hw-chip{display:inline-flex;align-items:center;gap:6px;border-radius:999px;padding:4px 8px;font-size:10px;font-weight:850;white-space:nowrap;background:#edf3f8;color:#506b82}
        .hw-chip.good{background:#e9f6ef;color:#28724b}.hw-chip.warn{background:#fff4dc;color:#9a671f}.hw-chip.bad{background:#faeaea;color:#9d4141}.hw-chip.off{background:#f0f2f5;color:#6b7580}
        .hw-alert{display:flex;align-items:flex-start;justify-content:space-between;gap:14px;padding:12px 13px;border:1px solid #e4ebf2;border-radius:13px;background:#fff;margin-bottom:8px}
        .hw-alert strong{font-size:12px;color:#1d3d59}.hw-alert small{display:block;margin-top:3px;color:#8292a2;font-size:11px}
        .hw-alert-priority{font-size:9px;font-weight:900;letter-spacing:.05em;padding:4px 7px;border-radius:999px}.hw-alert-priority.high{background:#faeaea;color:#9f4040}.hw-alert-priority.medium{background:#fff3da;color:#97631b}.hw-alert-priority.low{background:#edf3f8;color:#5f7182}
        .hw-profile-card{display:flex;align-items:center;gap:15px;border:1px solid #dfe7ef;border-radius:16px;background:#fff;padding:17px 18px;margin:4px 0 13px}
        .hw-profile-avatar{width:48px;height:48px;border-radius:14px;background:#153c61;color:#fff;display:grid;place-items:center;font-size:16px;font-weight:900;flex:0 0 auto}
        .hw-profile-name{font-size:21px;font-weight:900;color:#173750;letter-spacing:-.03em}.hw-profile-meta{font-size:12px;color:#7d8fa0;margin-top:4px}
        .hw-section-head{margin:17px 0 8px;font-size:14px;font-weight:900;color:#1b3c58}
        .hw-policy-note{padding:11px 13px;border-radius:12px;background:#f4f7fa;color:#63788b;font-size:11px;line-height:1.7}
        .hw-danger{border:1px solid #efcaca;border-radius:15px;background:#fff8f8;padding:15px 16px;margin-top:10px}.hw-danger strong{color:#9d4141}.hw-danger p{color:#7b6262;font-size:12px;margin:5px 0 0}
        [data-testid="stDataFrame"]{border-radius:12px;overflow:hidden}
        [data-testid="stMetric"]{border:1px solid #e3eaf1;border-radius:13px;background:white;padding:10px 12px}
        div[data-testid="stForm"]{border:1px solid #e2e9f0;border-radius:15px;background:#fff;padding:15px 16px}
        </style>
        """,
        unsafe_allow_html=True,
    )


def _metric_card(title: str, value: str, note: str = "") -> None:
    st.markdown(
        f"""
        <div class="hw-admin-card">
          <div class="hw-admin-card-title">{html.escape(title)}</div>
          <div class="hw-admin-card-value">{html.escape(value)}</div>
          <div class="hw-admin-card-note">{html.escape(note)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _chip(label: str, kind: str = "off") -> str:
    return f'<span class="hw-chip {html.escape(kind)}">{html.escape(label)}</span>'


def _top_header(page: str) -> None:
    c1, c2 = st.columns([1, .35], vertical_alignment="top")
    with c1:
        st.markdown(
            f"""
            <div class="hw-admin-kicker">HWARANG WORKSPACE　/　관리자 센터</div>
            <div class="hw-admin-title">{html.escape(_PAGE_LABELS[page])}</div>
            <div class="hw-admin-subtitle">{html.escape(_PAGE_SUBTITLES[page])}</div>
            """,
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            f'<div class="hw-admin-time">{datetime.now(_KST).strftime("%Y.%m.%d %H:%M")} · KST</div>',
            unsafe_allow_html=True,
        )


def _cached_reference_data(auth: HwarangAuthService, actor_id: str) -> dict[str, list[dict[str, Any]]]:
    key = "hw_admin_reference_cache"
    cached = st.session_state.get(key)
    now = time.time()
    if isinstance(cached, dict) and cached.get('actor') == actor_id and 0 <= now - float(cached.get("at") or 0) < 60:
        return dict(cached.get("data") or {})
    data = auth.admin_reference_data(actor_id)
    st.session_state[key] = {"at": now, "data": data, "actor": actor_id}
    return data


def _render_briefing_switch(auth, actor_id):
    rows = _safe_rows(auth, "/rest/v1/hwarang_briefing_operating_policy",
                      params={"select": "generation_enabled", "policy_key": "eq.WORKSPACE"})
    if len(rows) != 1 or not isinstance(rows[0].get("generation_enabled"), bool):
        st.error("브리핑 생성 설정을 확인할 수 없습니다.")
        return
    enabled = rows[0]["generation_enabled"]
    st.write("현재 새 브리핑 생성이 " + ("허용됩니다." if enabled else "중지되어 있습니다."))
    st.caption("이미 공개한 브리핑의 조회와 공유는 계속 이용할 수 있습니다.")
    # The button key ties the intent to the displayed state on concurrent edits.
    if st.button("새 브리핑 생성 중지" if enabled else "새 브리핑 생성 재개",
                 key=f"hw_briefing_switch_{enabled}"):
        requested = not enabled
        result = auth._request("POST", "/rest/v1/rpc/admin_set_briefing_service_enabled", admin=True,
                               json={"p_actor": actor_id, "p_expected": enabled, "p_enabled": requested})
        if result is not requested:
            st.error("브리핑 설정 저장 결과를 확인할 수 없습니다.")
            return
        st.rerun()


def _fetch_users(auth):
    return _cached_admin_read("reference:profiles", 15, lambda: _safe_rows(
        auth, "/rest/v1/profiles_admin_view",
        params={"select": "*", "order": "display_name.asc.nullslast,login_id.asc"},
    ))


def _render_dashboard(auth, actor_id):
    st.button("새로고침", key="hw_dashboard_refresh", on_click=_clear_admin_read_cache)
    users = _fetch_users(auth)
    with st.container(key="hw_control_stats"):
        cols = st.columns(3)
    cols[0].metric("전체 사용자", len(users))
    cols[1].metric("오늘 로그인", sum(_logged_in_today(user.get("last_login_at")) for user in users))
    cols[2].metric("비활성 계정", sum(not user.get("is_active") for user in users))
    rows = _cached_admin_read("dashboard:recent_logins", 15, lambda: _safe_rows(
        auth, "/rest/v1/hwarang_activity_log", params={
            "select": "user_id,app_code,created_at", "event_code": "eq.LOGIN_SUCCESS",
            "order": "created_at.desc", "limit": "12",
        },
    ))
    with st.container(horizontal=True, key="ws_admin_shortcuts"):
        for page, icon in (("accounts", "group"), ("access", "tune"), ("operations", "monitor_heart")):
            st.button(_PAGE_LABELS[page] + " 열기", icon=f":material/{icon}:", key="hw_dash_"+page,
                      on_click=_page_change, args=(page,))
    st.subheader("최근 로그인")
    names = {str(user["user_id"]): user.get("display_name") or user.get("login_id") for user in users}
    if rows:
        st.dataframe([{"시간": _fmt_relative(row.get("created_at")), "사용자": names.get(str(row.get("user_id")), "-"),
                       "로그인 앱": _APP_LABELS.get(row.get("app_code"), "-")} for row in rows],
                     hide_index=True, use_container_width=True)
    else:
        st.caption("아직 로그인 기록이 없습니다.")

    st.subheader("앱 연결 구성")
    st.caption("ACADEMY · 개편 중 (보험시험 CBT 운영)")
    st.caption("CALCULATOR · WORKSPACE 통합")


def _render_accounts(auth, actor_id):
    users = _fetch_users(auth)
    selected_id = st.session_state.get("hw_admin_selected_user_id")
    selected = next((row for row in users if str(row["user_id"]) == selected_id), None)
    if selected:
        _render_user_header(selected)
        st.button("이 계정의 기능 권한", icon=":material/tune:", on_click=_page_change, args=("access", selected_id))
        _user_permissions(auth, actor_id, selected_id)
        return
    filtered = _account_filters(users)
    if not filtered:
        st.info("조건에 맞는 계정이 없습니다.")
        return
    event = st.dataframe([{
        "사용자": row.get("display_name"), "로그인 ID": row.get("login_id"), "소속": row.get("organization_name"),
        "직책": row.get("position_name"), "시스템 권한": row.get("system_role_name"),
        "계정": "활성" if row.get("is_active") else "비활성", "최근 접속": _fmt_relative(row.get("last_login_at")),
        "보험시험 앱 접근": "허용" if row.get("academy_access") else "제한",
    } for row in filtered], hide_index=True, use_container_width=True, on_select="rerun",
        selection_mode="single-row", key="hw_admin_profile_table")
    indices = event.selection.rows
    if indices and 0 <= indices[0] < len(filtered) and st.button("선택 계정 상세", type="primary"):
        st.session_state["hw_admin_selected_user_id"] = str(filtered[indices[0]]["user_id"])
        refresh_current()


def _render_access(auth, actor_id):
    from .access_console import render_access, render_bulk, BULK
    if st.session_state.get("hw_admin_access_start"):
        st.session_state["hw_access_mode"] = "개인별"
    mode = st.segmented_control("설정 방식", ["전체 권한표","개인별","여러 명"], default="개인별", key="hw_access_mode",
                                label_visibility="collapsed")
    if mode=="전체 권한표":
        from .access_grid import render_grid
        st.session_state.pop("hw_admin_access_pending", None)
        st.session_state.pop(BULK, None)
        render_grid(auth,actor_id)
        return
    st.session_state.pop("hw_grid45_directory", None)
    users = {str(u["user_id"]):u for u in _fetch_users(auth)}
    if not users:
        st.info("표시할 계정이 없습니다.")
        return
    def label(uid):
        u = users[uid]
        return " · ".join(str(t) for t in (u.get("display_name"), u.get("login_id"), u.get("organization_name")) if t)
    if mode=="여러 명":
        st.session_state.pop("hw_admin_access_pending", None)
        render_bulk(auth, actor_id, users, _cached_reference_data(auth, actor_id), label)
        return
    st.session_state.pop(BULK, None)
    options = list(users)
    start = st.session_state.pop("hw_admin_access_start", None)
    if start in users:
        st.session_state["hw_admin_access_picker"] = start
    uid = st.selectbox("사용자 선택", options, index=None, format_func=label, key="hw_admin_access_picker",
                       placeholder="이름, 로그인 ID 또는 소속으로 검색")
    if uid not in users:
        st.session_state.pop("hw_admin_access_pending", None)
        return
    st.button("계정 · 조직 정보", icon=":material/person:", on_click=_page_change, args=("accounts", uid))
    snapshot = auth.admin_user_snapshot(actor_id, uid)
    render_access(auth, actor_id, uid, snapshot, _cached_reference_data(auth, actor_id))


def _page_change(page: str, uid=None) -> None:
    st.session_state["hw_admin_center_page"] = page
    for key in ("hw_admin_access_pending", "hw_admin_access_batch", "hw_admin_access_start", "hw_access_form",
                "hw_admin_selected_user_id", "hw_admin_asset_user_id"):
        st.session_state.pop(key, None)
    st.session_state.pop("hw_grid45_directory", None)
    if page == "access" and not uid:
        st.session_state["hw_access_mode"] = "전체 권한표"
    if uid and page == "access":
        st.session_state["hw_admin_access_start"] = uid
    if uid and page == "accounts":
        st.session_state["hw_admin_selected_user_id"] = uid


def _exit_admin_center() -> None:
    _page_change("dashboard")
    st.session_state["hw_admin_center_open"] = False

def _back_to_accounts() -> None:
    st.session_state.pop("hw_admin_selected_user_id", None)


# ---------------------------------------------------------------------------
# Dedicated administrator sidebar
# ---------------------------------------------------------------------------
def render_sidebar() -> None:
    current = st.session_state.setdefault("hw_admin_center_page", "dashboard")
    with st.sidebar:
        with st.container(key="ws_admin_nav"):
            from modules.shared.ui_components import sidebar_pin
            st.html('<div class="sig-brand"><img class="sig-mark" src="app/static/workspace-icon-192.png" alt="화랑"><div><strong>관리자 센터</strong><small>WORKSPACE</small></div>' + sidebar_pin() + '</div>')
            for group, items in _MENU:
                st.caption(group)
                for code, label, icon in items:
                    st.button(label, icon=f":material/{icon}:", key=f"hw_admin_nav_{code}",
                              type="primary" if current==code else "secondary", use_container_width=True,
                              on_click=_page_change, args=(code,))
            st.divider()
            st.button("WORKSPACE로 돌아가기", key="hw_admin_exit", icon=":material/arrow_back:",
                      use_container_width=True, on_click=_exit_admin_center)


# ---------------------------------------------------------------------------
# Accounts / User detail
# ---------------------------------------------------------------------------
def _account_filters(users: list[dict[str, Any]]) -> list[dict[str, Any]]:
    st.markdown('<div class="hw-section-head">사용자 계정</div>', unsafe_allow_html=True)
    c1, c2, c3, c4 = st.columns([1.7, 1, 1, 1])
    search = c1.text_input("검색", placeholder="이름 · ID · 소속 검색", label_visibility="collapsed", key="hw_admin_account_search")
    orgs = sorted({str(u.get("organization_name") or "") for u in users if u.get("organization_name")})
    positions = sorted({str(u.get("position_name") or "") for u in users if u.get("position_name")})
    org = c2.selectbox("소속", ["소속 전체", *orgs], label_visibility="collapsed", key="hw_admin_org_filter")
    position = c3.selectbox("직책", ["직책 전체", *positions], label_visibility="collapsed", key="hw_admin_position_filter")
    active = c4.selectbox("상태", ["계정 전체", "활성", "비활성"], label_visibility="collapsed", key="hw_admin_active_filter")

    q = search.strip().casefold()
    result = []
    for u in users:
        hay = " ".join(str(u.get(k) or "") for k in (
            "display_name", "login_id", "organization_name",
            "parent_organization_name", "position_name"
        )).casefold()
        if q and q not in hay:
            continue
        if org != "소속 전체" and u.get("organization_name") != org:
            continue
        if position != "직책 전체" and u.get("position_name") != position:
            continue
        if active == "활성" and not u.get("is_active"):
            continue
        if active == "비활성" and u.get("is_active"):
            continue
        result.append(u)
    return result


def _render_user_header(user: dict[str, Any]) -> None:
    st.button("← 계정 목록",key="hw_admin_back_users",on_click=_back_to_accounts)
    name = str(user.get("display_name") or user.get("login_id") or "사용자")
    initial = html.escape(name[:2].upper())
    state_chip = _chip("활성 계정", "good") if user.get("is_active") else _chip("비활성 계정", "off")
    role = _ROLE_LABELS.get(str(user.get("system_role_code") or "user"), str(user.get("system_role_name") or "일반 사용자"))
    st.markdown(
        f"""
        <div class="hw-profile-card">
          <div class="hw-profile-avatar">{initial}</div>
          <div style="flex:1">
            <div style="display:flex;align-items:center;gap:9px"><span class="hw-profile-name">{html.escape(name)}</span>{state_chip}</div>
            <div class="hw-profile-meta">{html.escape(str(user.get('login_id') or '-'))} · {html.escape(str(user.get('organization_name') or '-'))} · {html.escape(str(user.get('position_name') or '-'))} · {html.escape(role)}</div>
          </div>
          <div style="text-align:right"><div style="font-size:10px;color:#8b9aaa">최근 로그인</div><div style="font-size:12px;font-weight:800;color:#425c73;margin-top:4px">{html.escape(_fmt_relative(user.get('last_login_at')))}</div></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _apply_user_changes(auth: HwarangAuthService, actor_id: str, uid: str, changes: dict[str, Any]) -> None:
    updated = auth.admin_apply_user_changes(actor_user_id=actor_id, target_user_id=uid, **changes)
    if uid == actor_id:
        from modules.shared.identity_state import reconcile_identity
        previous = st.session_state.get("hwarang_auth") or {}
        state = dict(previous)
        state.update(profile=updated["profile"], app_access=updated["app_access"],
                     feature_permissions=updated["feature_permissions"], profile_checked_at=0)
        reconcile_identity(st.session_state, previous, state)
        st.session_state.update(hwarang_auth=state, login_profile=updated["profile"],
                                password_correct=True, login_user=auth.workspace_permission_role(updated['profile']),
                                hw_app_access=updated["app_access"], hw_feature_permissions=set(updated["feature_permissions"]))
    st.session_state.pop("hw_admin_reference_cache", None); _clear_admin_read_cache()
    st.success("계정 정보를 저장했습니다.")
    if uid == actor_id:
        st.rerun()  # Re-evaluate the shell and access after self-permission changes.
    refresh_current()


def _user_permissions(auth: HwarangAuthService, actor_id: str, uid: str) -> None:
    snapshot = auth.admin_user_snapshot(actor_id, uid)
    refs = _cached_reference_data(auth, actor_id)
    profile = snapshot["profile"]
    current_access = dict(snapshot.get("app_access") or {})

    from .account_security import render_admin_recovery
    render_admin_recovery(auth, actor_id, profile, current_access)

    positions = [r for r in refs.get("positions", []) if r.get("is_active", True)]
    orgs = [r for r in refs.get("organizations", []) if r.get("is_active", True)]
    st.markdown('<div class="hw-section-head">기본 정보</div>', unsafe_allow_html=True)
    from .organization_picker import render_affiliation, valid_affiliation, render_managers
    position_code, organization_unit_id = render_affiliation(orgs, positions, profile, 'hw_affiliation_'+uid)
    managers = render_managers(auth, actor_id, uid, organization_unit_id, 'hw_managers_'+uid)
    with st.form(f"hw_admin_user_permissions_v2_{uid}", clear_on_submit=False):
        c1, c2 = st.columns(2, gap="large")
        with c1:
            display_name = st.text_input("이름", value=str(profile.get("display_name") or ""))
            current_role = str(profile.get("role") or "user")
            role_codes = list(_ROLE_LABELS)
            role = st.selectbox(
                "시스템 권한",
                role_codes,
                index=role_codes.index(current_role) if current_role in role_codes else 0,
                format_func=lambda x: _ROLE_LABELS[x],
            )
            is_active = st.toggle("계정 활성", value=bool(profile.get("is_active")))
        with c2:
            st.text_input("로그인 ID", value=str(profile.get("login_id") or ""), disabled=True)

        submitted = st.form_submit_button("변경사항 저장", type="primary", use_container_width=True)

    if submitted:
        if not valid_affiliation(position_code, organization_unit_id, orgs):
            st.error('직책에 맞는 소속을 선택해 주세요.'); return
        changes = {
            "display_name": display_name,
            "role": role,
            "is_active": bool(is_active),
            "organization_unit_id": organization_unit_id,
            "position_code": position_code,
            **managers,
            # The legacy profile RPC requires this acknowledgement only for self edits.
            "app_access": {"workspace": True} if actor_id == uid else {},
            "permissions": {},
        }
        dangerous = (
            role != current_role
            or bool(is_active) != bool(profile.get("is_active"))
        )
        if dangerous:
            st.session_state[f"hw_pending_danger_user_{uid}"] = changes
        else:
            _apply_user_changes(auth, actor_id, uid, changes)

    pending_key = f"hw_pending_danger_user_{uid}"
    pending = st.session_state.get(pending_key)
    if pending:
        st.warning("시스템 권한 또는 계정 상태가 변경됩니다. 한 번 더 확인해 주세요.")
        c1, c2 = st.columns(2)
        if c1.button("취소", key=f"hw_cancel_danger_{uid}", use_container_width=True):
            st.session_state.pop(pending_key, None)
            refresh_current()
        if c2.button("위험 변경 적용", key=f"hw_apply_danger_{uid}", type="primary", use_container_width=True):
            st.session_state.pop(pending_key, None)
            _apply_user_changes(auth, actor_id, uid, pending)


def _render_activity(auth: HwarangAuthService, actor_id: str) -> None:
    """Show administrative changes without exposing payloads."""
    from .permissions import PERMISSIONS
    from .access_console import DISPLAY
    labels = {item.code: DISPLAY.get(item.code, item.display_name) for item in PERMISSIONS}
    users = {str(u["user_id"]): u for u in _fetch_users(auth)}

    def name(uid):
        user = users.get(str(uid), {})
        return user.get("display_name") or user.get("login_id") or "—"

    table = []
    for row in auth.admin_audit_log(actor_id, limit=200):
        details = row.get("details") or {}
        action = row.get("action")
        changes = []
        if action == "account_permissions_updated" and isinstance(details, dict):
            for key, lookup in (("permissions", labels), ("app_access", _APP_LABELS)):
                values = details.get(key)
                if isinstance(values, dict):
                    changes.extend(lookup[k] + (" 허용" if value else " 제한")
                                   for k, value in values.items() if k in lookup and isinstance(value, bool))
        table.append({"시간": _fmt_dt(row.get("created_at")),
                      "관리자": name(row.get("actor_user_id")), "대상": name(row.get("target_user_id")),
                      "작업": _ADMIN_ACTION_LABELS.get(action, "관리 설정 변경"),
                      "저장된 설정": " · ".join(changes) or "—"})
    if table:
        st.dataframe(table, hide_index=True, use_container_width=True)
    else:
        st.caption("표시할 변경 이력이 없습니다.")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


@st.fragment
def render(auth: HwarangAuthService) -> None:
    _inject_css()
    try:
        actor_id, _viewer = _require_actor(auth)
    except HwarangAuthError as exc:
        st.error(str(exc))
        return

    page = str(st.session_state.setdefault("hw_admin_center_page", "dashboard"))
    if page not in _PAGE_LABELS:
        page = "dashboard"
        st.session_state["hw_admin_center_page"] = page

    from modules.shell.page_slot import page_slot
    with page_slot('admin:'+page):
        with st.container(key="hw_control_heading"):
            _top_header(page)
        try:
            if page == "dashboard":
                _render_dashboard(auth, actor_id)
            elif page == "operations":
                from modules.shared.operations_ui import render as render_operations
                render_operations(auth, actor_id)
            elif page == "accounts":
                _render_accounts(auth, actor_id)
            elif page == "access":
                _render_access(auth, actor_id)
            elif page == "changes":
                _render_activity(auth, actor_id)
            elif page == "briefing_switch":
                _render_briefing_switch(auth, actor_id)
        except HwarangAuthError as exc:
            st.error(str(exc))
