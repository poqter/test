"""Single home and sidebar implementation for the Stage 2 framework."""
from __future__ import annotations

import html
import time
from typing import Callable

import streamlit as st

from modules.shell.app_registry import APP_BY_ID, SEARCH_ALIASES, AppSpec, home_tools
from modules.resources.insurer_portal import render_home_quick_search
from modules.shared.external_apps import external_app_url
from modules.shared.hwarang_auth import HwarangAuthError, HwarangAuthService, SupabaseConfig

# Tickets are prepared only after an explicit app-open request. Background page
# rendering must not leave an already-expired, one-time URL on the screen.
_EXTERNAL_LAUNCH_CACHE_SECONDS = 45.0


def _external_launch_context(app: AppSpec) -> tuple[str, str, str] | None:
    """Read app configuration and the current permission gate without an RPC."""
    if not app.external_app_key or ("ws_allowed_ids" in st.session_state and app.id not in st.session_state["ws_allowed_ids"]):
        return None
    target = external_app_url(app.external_app_key)
    target_app = "academy" if app.id == "academy" else "workspace" if app.id == "sales_activity" else ""
    state = st.session_state.get("hwarang_auth") or {}
    if app.id == "sales_activity" and (
        not state.get("access_token") or "workspace.sales_activity" not in state.get("feature_permissions", [])
    ):
        return None
    profile = state.get("profile") or {}
    uid = str(profile.get("id") or "")
    app_access = st.session_state.get("hw_app_access") or {}
    if not (target and uid and target_app and app_access.get(target_app, False)):
        return None
    return target_app, uid, target


def _external_launch_url(app: AppSpec, *, fresh: bool = False, mode: str | None = None) -> str:
    """Issue a fresh ticket on request; keep the database's one-time/60s policy."""
    context = _external_launch_context(app)
    if context is None:
        return ""
    target_app, uid, target = context
    cache_key = f"hw.external_launch.{target_app}"
    now = time.time()
    cached = st.session_state.get(cache_key)
    if not fresh and isinstance(cached, dict):
        if (
            cached.get("user_id") == uid
            and cached.get("target") == target
            and 0 <= now - float(cached.get("issued_at") or 0) < _EXTERNAL_LAUNCH_CACHE_SECONDS
        ):
            return str(cached.get("url") or "")

    try:
        auth = HwarangAuthService(SupabaseConfig.from_mapping(st.secrets))
        url = auth.create_launch_ticket(user_id=uid, target_app=target_app, target_url=target)
    except HwarangAuthError:
        st.session_state.pop(cache_key, None)
        return ""

    st.session_state[cache_key] = {
        "user_id": uid,
        "target": target,
        "url": url,
        "issued_at": now,
    }
    return url


def _navigate_once(navigate: Callable[..., object], page_id: str, mode: str | None = None) -> None:
    """Change route in a widget callback; Streamlit supplies the single rerun."""
    navigate(page_id, mode, state=st.session_state)


def _launch_widget(
    app: AppSpec, label: str, *, key: str, primary: bool = False,
    help_text: str | None = None, navigate: Callable[..., object] | None = None,
    mode: str | None = None,
) -> bool:
    """Render navigation; prepare a protected-app ticket only when requested."""
    from modules.shared.maintenance import blocked
    profile = (st.session_state.get("hwarang_auth") or {}).get("profile") or {}
    if blocked(app.id, profile):
        st.button("🔒 " + label + " · 기능 정비 중", key=key, disabled=True, use_container_width=True)
        return False
    if app.external_app_key:
        from modules.shared.one_click_launch import launch_button
        launch_button(label + " ↗", key=key, primary=primary,
                      disabled=_external_launch_context(app) is None,
                      issue_url=lambda: _external_launch_url(app, fresh=True, mode=mode))
        return False
    kwargs = {}
    if key=="hw_sidebar_silson_estimate":
        kwargs["icon"] = ":material/medical_services:"
    if navigate is not None:
        kwargs.update(on_click=_navigate_once, args=(navigate, app.id, mode))
    return st.button(
        label, key=key, help=help_text,
        type="primary" if primary else "secondary", use_container_width=True, **kwargs,
    )

def _search_text(app: AppSpec) -> str:
    return " ".join((app.label, app.description, *app.keywords)).lower()


def _matches(query: str, allowed: set[str]) -> list[tuple[AppSpec, str | None]]:
    found: dict[str, tuple[AppSpec, str | None]] = {}
    # Search intent is handled by the destination route.
    for alias, (page_id, _mode) in SEARCH_ALIASES.items():
        if page_id in allowed and query in alias.lower():
            found[page_id] = (APP_BY_ID[page_id], _mode if page_id == 'quick_calculators' else None)
    for app in APP_BY_ID.values():
        if app.id in allowed and query in _search_text(app):
            found.setdefault(app.id, (app, None))
    return sorted(found.values(), key=lambda item: item[0].order)


@st.dialog("업데이트 안내", width="large")
def notice_dialog(notice: dict[str, object]) -> None:
    st.caption(str(notice["date"]))
    st.subheader(str(notice["title"]))
    for item in notice["items"]:
        st.write("• " + str(item))


@st.dialog("작업자료와 이용 안내")
def usage_dialog() -> None:
    st.write("처음에는 고객 자료 없이 연습하세요. 업무를 마치면 내려받은 파일을 확인하고 공용 PC에서는 로그아웃하세요.")
    st.markdown("**1. 업무 찾기**  \n홈에서 업무를 고르거나 왼쪽 메뉴에서 검색하세요. 휴대폰에서는 먼저 왼쪽 위 메뉴를 여세요.")
    st.markdown("**2. 보장분석 연습**  \n보장 분석 도우미가 보이면 ‘가상 예시로 연습하기’를 켜세요. 결과 엑셀에서 예시 계약 두 건의 보험료와 보장 금액을 살펴보세요.")
    st.markdown("**3. 전달 전 확인**  \n고객명, 적용 연도, 금액 단위와 누락 항목을 대조하세요. 이관 DB정리에서는 색이 표시된 셀을 원본과 확인하세요.")
    for title, body in [
        ('🔎 메뉴와 원수사 찾기','홈 맨 위는 원수사 검색입니다. 업무 메뉴는 사이드바 검색에서 찾습니다. ACADEMY와 CALCULATOR는 별도 앱이며 같은 계정 권한을 사용합니다.'),
        ('📎 파일을 사용하는 업무','보장분석·컨벤션·썸머·매니저·수수료는 화면에 안내된 원본 양식을 사용하세요. 먼저 개인 정보를 제거한 사본으로 검사하고, 처리 결과의 누락·중복·미매칭 건을 확인한 뒤 내보내세요.'),
        ('🧮 계산 결과 확인','계산기의 입력 단위, 적용 기준일, 가정을 확인하세요. 조건을 바꿨다면 다시 계산해야 출력물에도 반영됩니다. 현재 탭과 새 탭 중 편한 방식으로 열 수 있습니다.'),
        ('🎓 교육과 실습','아카데미에서 계정에 배정된 교육과 자료, 현재 학습 진도를 확인하세요. 실습에는 고객 개인정보를 입력하지 마세요.'),
        ('💬 화면이 멈췄을 때','먼저 저장 결과를 확인하세요. 처리 중인 작업을 여러 번 누르면 중복될 수 있습니다. 오류가 계속되면 고객 정보 없이 업무 이름, 발생 시각, 오류 번호만 관리자에게 알려 주세요.'),
        ('📰 브리핑과 고객 공유','게시 날짜와 출처를 먼저 확인하세요. 고객 공유는 검수된 공개용 내용의 미리보기를 확인한 뒤 진행합니다. 생성 실패 시 운영 관리에서 원인과 미확인 비용을 확인합니다.'),
        ('🔐 계정과 권한','내 계정에서 비밀번호를 변경할 수 있습니다. 메뉴가 보이지 않으면 관리자에게 앱 접근과 기능 권한을 확인해 달라고 요청하세요.')]:
        with st.expander(title):st.write(body)


def render_sidebar(allowed_ids: list[str], navigate: Callable[..., object], logout: Callable[..., object], notice: dict[str, object]) -> None:
    allowed = set(allowed_ids)
    with st.sidebar:
        with st.container(key="hw_sidebar_header"):
            from modules.shared.ui_components import sidebar_pin
            st.html('<div class="sig-brand"><img class="sig-mark" src="app/static/workspace-icon-192.png" alt="화랑 WORKSPACE"><div><strong>화랑</strong><small>WORKSPACE</small></div>' + sidebar_pin() + '</div>')
            st.button(
                "홈", icon=":material/home:", key="v2_nav_home", use_container_width=True,
                type="primary" if st.session_state.get("active_app") == "home" else "secondary",
                on_click=_navigate_once, args=(navigate, "home", None),
            )
            if "sales_activity" in allowed:
                _launch_widget(APP_BY_ID["sales_activity"], "영업활동 관리", key="hw_sidebar_sales", navigate=navigate)
            if "briefing" in allowed:
                st.button(
                    "뉴스 브리핑", icon=":material/newspaper:", key="hw_sidebar_briefing", use_container_width=True,
                    type="primary" if st.session_state.get("active_app") == "briefing" else "secondary",
                    on_click=_navigate_once, args=(navigate, "briefing", None),
                )
            if "analyzer" in allowed:
                with st.container(key="hw_sidebar_quick"):
                    st.button(
                        "보장 분석 시작", icon=":material/shield:", key="hw_sidebar_analyzer", use_container_width=True,
                        on_click=_navigate_once, args=(navigate, "analyzer", None),
                    )
            if "silson_estimate" in allowed:
                _launch_widget(APP_BY_ID["silson_estimate"], "실손 예상금 계산기", key="hw_sidebar_silson_estimate", navigate=navigate)
            query = st.text_input("기능 빠른 검색", placeholder="상령일, 문자, 실손…", key="sig_nav_search", icon=":material/search:", label_visibility="collapsed").strip().lower()
        matched_ids = {app.id for app, _mode in _matches(query, allowed)} if query else allowed
        any_match = False
        for label, _, group, keys in _HOME_TOPICS:
            apps = [APP_BY_ID[item] for item in keys if item in allowed and item in matched_ids]
            if not apps:
                continue
            any_match = True
            icon = {"consult":"forum","compare":"calculate","performance":"monitoring","resources":"menu_book"}[group]
            with st.expander(label, icon=f":material/{icon}:", expanded=bool(query) or st.session_state.get("active_app") in {app.id for app in apps}):
                for app in apps:
                    _launch_widget(
                        app, app.label, key="v2_nav_" + app.id,
                        primary=st.session_state.get("active_app") == app.id, navigate=navigate,
                    )
        if query and not any_match:
            st.caption("검색 결과가 없습니다.")
        st.divider()
        from modules.shell.workspace_install import sidebar_button
        sidebar_button()
        if st.button("이용 안내", icon=":material/help_outline:", key="sig_usage", use_container_width=True):
            usage_dialog()
        if st.button("최근 업데이트", icon=":material/history:", key="sig_update", use_container_width=True):
            notice_dialog(notice)
        profile = st.session_state.get("login_profile") or {}
        account_name = str(profile.get("display_name") or profile.get("login_id") or "")
        account_meta = " · ".join(
            item for item in (str(profile.get("organization_name") or ""), str(profile.get("position_name") or "")) if item
        )
        st.caption("접속 계정 · " + account_name + ((" · " + account_meta) if account_meta else ""))
        st.button(
            "로그아웃", icon=":material/logout:", key="v2_logout", use_container_width=True, on_click=logout,
        )
        st.caption("Planned & Built by 박병선 팀장")


# The sidebar and home share registry order. Only the home lifts permitted
# tools out of their normal group. Never grant a permission from presentation.
_HOME_TOPICS = (
    ("고객 상담", "💬", "consult", home_tools("consult")),
    ("보험 비교 · 계산", "🧮", "compare", home_tools("compare")),
    ("실적 관리", "📈", "performance", home_tools("performance")),
    ("자료 · 교육", "📚", "resources", home_tools("resources")),
)
_FEATURED = ("analyzer", "product_compare", "contract_image_excel")


def _home_sections(allowed):
    featured = tuple(key for key in _FEATURED if key in allowed)
    if featured:
        yield "", "featured", featured
    for label, _, section, keys in _HOME_TOPICS:
        visible = tuple(key for key in keys if key in allowed and key not in featured)
        if visible:
            yield label.replace("자료 · 교육", "자료·교육"), section, visible


# Optional short labels for the compact launcher. AppSpec remains authoritative.
_HOME_DETAILS = {
    "analyzer": ("shield", "고객별 보장 현황과 납입 내역"),
    "certificate_package": ("folder", "표지·속지·라벨을 한 번에"),
    "product_compare": ("bar_chart", "같은 보장 기준으로 보험료 비교"),
    "contract_image_excel": ("database", "이관 계약 화면을 엑셀로 정리"),
    "remodeling": ("edit_square", "변경안 비교와 고객용 엑셀 제작"),
    "consultation_helper": ("chat", "고객 맞춤 상담 질문 구성"),
    "coverage_proposal": ("monitoring", "현재 보험과 추천 제안 비교"),
    "comparison_builder": ("table_chart", "가입안별 보험료와 보장 비교"),
    "insurance_claim_guide": ("assignment_turned_in", "청구 서류와 관련 담보 확인"),
    "surgery_search": ("search", "수술명으로 참고 분류 검색"),
    "image_to_pdf": ("description", "병합 · 압축 · 분할 저장"),
    "silson_estimate": ("medical_services", "영수증으로 예상 보험금 확인"),
    "silson_generation_comparison": ("layers", "세대별 보장 차이 확인"),
    "quick_calculators": ("calculate", "보험 · 세금 · 생활자금 계산"),
    "deposit_vs_shortpay": ("savings", "10년 기준 예상 결과 비교"),
    "renewal_vs_nonrenewal": ("autorenew", "장기 총납입액 비교"),
    "inheritance_tax": ("account_balance", "상속 재산과 예상 세액 계산"),
    "convention": ("emoji_events", "계약 실적과 달성 여부 확인"),
    "summer": ("sunny", "7월과 8월 업적 계산"),
    "manager_results": ("leaderboard", "지점 실적 환산금액 집계"),
    "commission_calculator": ("account_balance_wallet", "상품별 예상 수당 계산"),
    "insurer_portal": ("folder_open", "보험사 전산 · 연락처 · 공식 자료"),
    "insurance_cbt": ("quiz", "모의시험 응시와 결과 확인"),
    "academy": ("school", "교육 · 실습 · 평가 · 상담 시뮬레이션"),
}


def _home_tile(key, allowed, profile, navigate):
    from modules.shared.maintenance import MAINTENANCE, blocked

    app = APP_BY_ID[key]
    icon, description = _HOME_DETAILS.get(key, ("folder", app.description))
    if blocked(key, profile):
        with st.container(key="brand_locked_" + key):
            st.markdown("**🔒 " + app.label + "**")
            st.caption("기능 정비 중 · " + MAINTENANCE[key])
            if key == "coverage_proposal" and "comparison_builder" in allowed:
                st.caption("가입안 비교는 " + APP_BY_ID["comparison_builder"].label + "에서 할 수 있습니다.")
            st.button("이용 준비 중", key="locked_" + key, disabled=True)
        return
    if app.external_app_key:
        from modules.shared.one_click_launch import launch_button
        with st.container(key="brand_external_" + key):
            launch_button(
                app.label + " ↗", key="brand_launch_" + key,
                disabled=_external_launch_context(app) is None,
                issue_url=lambda: _external_launch_url(app, fresh=True),
                card={"title": app.label, "description": description, "icon": "🎓"},
            )
        return

    # One native, focusable control. No separate markup layer or hit overlay.
    # Only the guide's anchor needs a dedicated container. Other buttons own
    # their grid cell directly, including the portal's per-tool CSS hooks.
    if key == "analyzer":
        target = st.container(key="brand_feature_analysis")
        button = "brand_analyze"
    else:
        target = st
        button = "brand_tile_" + key
    target.button(
        f"**{app.label}** *열기*  \n{description}", key=button, width="stretch",
        icon=None if key in _FEATURED else f":material/{icon}:",
        on_click=_navigate_once, args=(navigate, key),
    )


def render_home(allowed_ids, navigate, notice):
    allowed = set(allowed_ids)
    profile = st.session_state.get("login_profile") or {}
    name = html.escape(str(profile.get("display_name") or profile.get("login_id") or "사용자"))
    meta = " · ".join(str(profile.get(k) or "") for k in ("organization_name", "position_name")).strip(" ·")
    with st.container(key="brand_welcome"):
        left, right = st.columns([1.2, 1], vertical_alignment="center")
        left.markdown(
            '<div class="ws-context">화랑 WORKSPACE' + ("　/　" + html.escape(meta) if meta else "")
            + '</div><h1>안녕하세요, ' + name + '님.</h1>', unsafe_allow_html=True,
        )
        with right:
            if st.button("처음 이용 안내", key="brand_start_guide", icon=":material/help_outline:"):
                usage_dialog()
            if "insurer_portal" in allowed:
                render_home_quick_search()

    briefing_slot = None
    if allowed.intersection(("sales_activity", "briefing")):
        with st.container(key="ws_daily", horizontal=True):
            if "sales_activity" in allowed:
                from modules.shared.one_click_launch import launch_button
                app = APP_BY_ID["sales_activity"]
                with st.container(key="ws_activity"):
                    launch_button(
                        "영업활동 관리 ↗", key="brand_launch_sales_activity",
                        disabled=_external_launch_context(app) is None,
                        issue_url=lambda: _external_launch_url(app, fresh=True),
                        card={"title": "영업활동 관리", "description": "내 일정 · 일일 기록 · 주간 기록", "icon": "📅"},
                    )
            if "briefing" in allowed:
                briefing_slot = st.container(key="brand_briefing")

    # Keep the existing disabled maintenance tile without granting a route.
    from modules.shared.maintenance import blocked
    display = allowed
    if "comparison_builder" in allowed and blocked("coverage_proposal", profile):
        display = allowed | {"coverage_proposal"}
    for label, section, keys in _home_sections(display):
        if label:
            st.subheader(label, anchor=False)
        with st.container(key="brand_grid_" + section, horizontal=True):
            for key in keys:
                _home_tile(key, allowed, profile, navigate)

    # All menu widgets exist before any briefing work starts.
    if briefing_slot is not None:
        from modules.shell.home_briefing import summary_job
        from modules.shared.hwarang_auth import SupabaseConfig
        try:
            job = summary_job(SupabaseConfig.from_mapping(st.secrets))
        except Exception:
            job = None
        def briefing_status(*, ready=False):
            info, action = st.columns([4, 1.2], vertical_alignment="center")
            if not ready:
                headline = info.empty()
                detail_slot = info.empty()
                headline.markdown("**오늘의 뉴스 브리핑 · 게시 상태 확인 중**")
                detail_slot.caption("최신 공개 자료를 확인하고 있습니다.")
            else:
                headline = detail_slot = info
            with action:
                opened = _launch_widget(APP_BY_ID["briefing"], "브리핑 보기 →",
                                        key="brand_briefing_open", navigate=navigate)
                if opened and not ready:
                    st.rerun()  # Leave the fragment when the route changes.
            status, detail = "게시 상태 확인 지연", "브리핑센터에서 확인해 주세요."
            if job is not None:
                try:
                    status, detail = job.result(timeout=20)
                except Exception:
                    pass
            if status == "게시 상태 확인 지연":
                if info.button("게시 상태 다시 확인", key="brand_retry_status"):
                    st.rerun()
            headline.markdown("**오늘의 뉴스 브리핑 · " + status + "**")
            detail_slot.caption(detail or "브리핑센터에서 자료를 확인하세요.")

        with briefing_slot:
            # Completed public summaries need neither a parallel worker nor
            # placeholder updates. Slow reads must never block other menus.
            if job is not None and job.done() and not job.cancelled() and job.exception() is None:
                briefing_status(ready=True)
            else:
                st.fragment(briefing_status, parallel=True)()
