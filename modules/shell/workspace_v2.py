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

_ICONS = {
    "family": '<svg viewBox="0 0 24 24"><circle cx="9" cy="7" r="3"/><circle cx="17" cy="8" r="2.5"/><path d="M3 21v-2a6 6 0 0 1 12 0v2M16 14a5 5 0 0 1 5 5v2"/></svg>',
    "coins": '<svg viewBox="0 0 24 24"><ellipse cx="10" cy="5" rx="7" ry="3"/><path d="M3 5v5c0 4 14 4 14 0V5M3 10v5c0 2 4 3 7 3M3 15v3c0 2 4 3 7 3"/><circle cx="17" cy="17" r="4"/><path d="M17 15v4"/></svg>',
    "consultation": '<svg viewBox="0 0 24 24"><path d="M5 4h14v12H9l-4 4z"/><path d="M8 8h8M8 12h5"/></svg>',
    "calculator": '<svg viewBox="0 0 24 24"><rect x="5" y="3" width="14" height="18" rx="2"/><path d="M8 7h8M8 11h2M12 11h2M16 11h1M8 15h2M12 15h2M16 15h1"/></svg>',
    "analysis": '<svg viewBox="0 0 24 24"><path d="M12 3l8 3v5c0 5-3 8-8 10-5-2-8-5-8-10V6z"/><path d="m8.5 11.5 2.5 2.5 4.5-5"/></svg>',
    "materials": '<svg viewBox="0 0 24 24"><path d="M7 3h10v18H7z"/><path d="M10 8h4M9 12h6M9 16h6"/></svg>',
    "education": '<svg viewBox="0 0 24 24"><path d="M3 6l9-3 9 3-9 3z"/><path d="M6 8v6c3 2 9 2 12 0V8M21 6v8"/></svg>',
    "official": '<svg viewBox="0 0 24 24"><rect x="5" y="3" width="14" height="18" rx="1"/><path d="M9 21v-5h6v5M8 7h2m4 0h2M8 11h2m4 0h2"/></svg>',
    "performance": '<svg viewBox="0 0 24 24"><path d="M4 20V10M10 20V6M16 20V3M22 20H2"/></svg>',
    "compare": '<svg viewBox="0 0 24 24"><path d="M7 5h13M17 2l3 3-3 3M17 19H4M7 16l-3 3 3 3"/></svg>',
    "remodeling": '<svg viewBox="0 0 24 24"><path d="M20 9a8 8 0 0 0-14-4L3 8m0-5v5h5M4 15a8 8 0 0 0 14 4l3-3m0 5v-5h-5"/></svg>',
    "tax": '<svg viewBox="0 0 24 24"><path d="M6 3h12v18H6zM9 8h6M9 12h2M13 12h2M9 16h6"/></svg>',
    "claim": '<svg viewBox="0 0 24 24"><rect x="5" y="4" width="14" height="17" rx="2"/><rect x="8" y="2" width="8" height="4" rx="1"/><path d="m8 12 2.5 2.5 5-5M8 18h8"/></svg>',
    "medical": '<svg viewBox="0 0 24 24"><path d="M5 3v7a5 5 0 0 0 10 0V3M8 3v6a2 2 0 0 0 4 0V3M10 15v2a4 4 0 0 0 8 0v-1"/><circle cx="18" cy="13" r="3"/></svg>',
}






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


def _set_home_topic(label: str) -> None:
    st.session_state["hw_home_topic"] = label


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
    if navigate is not None:
        kwargs = {"on_click": _navigate_once, "args": (navigate, app.id, mode)}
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
            st.markdown('<div class="sig-brand"><img class="sig-mark" src="app/static/workspace-icon-192.png" alt="화랑 WORKSPACE"><div><strong>화랑</strong><small>WORKSPACE</small></div></div>', unsafe_allow_html=True)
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
            query = st.text_input("기능 빠른 검색", placeholder="상령일, 문자, 실손…", key="sig_nav_search").strip().lower()
        matched_ids = {app.id for app, _mode in _matches(query, allowed)} if query else allowed
        any_match = False
        for topic in _HOME_TOPICS:
            apps = [APP_BY_ID[item] for item in topic[4] if item in allowed and item in matched_ids]
            if not apps:
                continue
            any_match = True
            with st.expander({"고객 상담":"💬 고객 상담", "보험 비교 · 계산":"🧮 보험 비교 · 계산", "실적 관리":"📈 실적 관리", "자료 · 교육":"📚 자료 · 교육"}.get(topic[0], topic[0]), expanded=bool(query) or st.session_state.get("active_app") in {app.id for app in apps}):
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






# Home tabs only change the visible tool set; registered destinations and permissions stay authoritative.
_HOME_TOPICS = (
    ("고객 상담", "CUSTOMER CONSULTING", "고객 상담을 준비하세요", "보장을 살펴보고, 고객에게 맞는 제안을 정리합니다.",
     home_tools("consult")),
    ("보험 비교 · 계산", "COMPARE & CALCULATE", "선택지를 명확하게 비교하세요", "보장과 숫자를 나란히 놓고 판단할 수 있습니다.",
     home_tools("compare")),
    ("실적 관리", "PERFORMANCE MANAGEMENT", "업무 결과를 한눈에 확인하세요", "실적과 수수료를 정리하고 흐름을 살펴봅니다.",
     home_tools("performance")),
    ("자료 · 교육", "RESOURCES & LEARNING", "업무 자료를 찾아보세요", "원수사 정보와 교육 자료를 한곳에서 확인합니다.",
     home_tools("resources")),
)




# Home-specific symbols and tones keep each task visually recognizable.
_HOME_ICON_STYLES = {
    "silson_estimate": ("medical", "blue"),
    "analyzer": ("analysis", "blue"),
    "remodeling": ("remodeling", "teal"),
    "deposit_vs_shortpay": ("coins", "amber"),
    "renewal_vs_nonrenewal": ("remodeling", "teal"),
    "inheritance_tax": ("family", "violet"),
    "quick_calculators": ("calculator", "amber"),
    "consultation_helper": ("consultation", "violet"),
    "academy": ("education", "violet"),
    "convention": ("performance", "teal"),
    "summer": ("performance", "amber"),
    "manager_results": ("performance", "violet"),
    "commission_calculator": ("coins", "amber"),
}


_PREMIUM_EMOJI = {
    "image_to_pdf": "📄",
    "silson_estimate": "🧾", "analyzer": "🛡️", "remodeling": "🔄", "consultation_helper": "💬",
    "surgery_search": "🔎", "coverage_proposal": "📈", "comparison_builder": "📊", "product_compare": "📑", "insurance_claim_guide": "📋", "silson_generation_comparison": "🔍",
    "quick_calculators": "🧮", "deposit_vs_shortpay": "🌱", "renewal_vs_nonrenewal": "⚖️",
    "inheritance_tax": "🏛️", "convention": "🏆", "summer": "☀️", "manager_results": "📈",
    "commission_calculator": "💼", "insurer_portal": "📂", "academy": "🎓", "insurance_cbt": "📝", "briefing": "📰",
}


_HOME_SHORT_COPY = {
 'image_to_pdf':'PDF·이미지 병합·압축·분할 저장',
 'analyzer':'보험사 자료를 고객용 보장분석으로 변환', 'remodeling':'변경안을 비교하고 고객용 엑셀 제작',
 'surgery_search':'수술명으로 1~3종·1~5종 참고 분류 검색','coverage_proposal':'현재 보험과 추천 제안 비교','consultation_helper':'고객에게 필요한 상담 질문 구성','comparison_builder':'가입안별 보험료·보장을 PDF로 비교',
 'product_compare':'특약별 환산보험료 비교와 조합 설계',
 'insurance_claim_guide':'청구 서류와 관련 담보 확인','silson_generation_comparison':'세대별 보장 차이 확인',
 'quick_calculators':'보험·세금·생활 계산','deposit_vs_shortpay':'10년 기준 예상 결과 비교',
 'renewal_vs_nonrenewal':'장기 총납입액 비교','convention':'계약 실적과 달성 여부',
 'summer':'7·8월 업적 계산','manager_results':'지점 실적 환산금액','commission_calculator':'예상 수당 계산',
 'insurer_portal':'보험사 전산·연락처·공식자료','academy':'교육·실습·평가·상담 시뮬레이션'}

def render_home(allowed_ids, navigate, notice):
    from modules.shared import brand_ui as ui
    ui.apply()
    allowed=set(allowed_ids)
    profile=st.session_state.get('login_profile') or {}
    ui.identity('WORKSPACE',profile)
    with st.container(key='brand_welcome'):
        left,right=st.columns([1,1.1],vertical_alignment='center')
        left.markdown('<h1>안녕하세요, '+html.escape(str(profile.get('display_name') or profile.get('login_id') or '사용자'))+'님</h1>',unsafe_allow_html=True)
        if left.button('처음 이용 안내', key='brand_start_guide', icon=':material/help_outline:'):
            usage_dialog()
        if 'insurer_portal' in allowed:
            with right:render_home_quick_search()
    if 'sales_activity' in allowed:
        from modules.shared.one_click_launch import launch_button
        app = APP_BY_ID["sales_activity"]
        launch_button("영업활동 관리 ↗", key="brand_launch_sales_activity",
                      disabled=_external_launch_context(app) is None,
                      issue_url=lambda: _external_launch_url(APP_BY_ID["sales_activity"], fresh=True),
                      card={"title": "영업활동 관리", "description": "내 일정 · 일일 기록 · 주간 기록", "icon": "📅"})
    briefing_slot = st.container(key='brand_briefing') if 'briefing' in allowed else None
    def tile(key):
        app=APP_BY_ID[key];copy=_HOME_SHORT_COPY.get(key,app.description);icon=_PREMIUM_EMOJI.get(key,'📁')
        from modules.shared.maintenance import blocked, MAINTENANCE
        if blocked(key, profile):
            with st.container(key='brand_locked_'+key, border=True):
                st.markdown('**🔒 '+app.label+'**')
                st.caption('기능 정비 중 · ' + MAINTENANCE[key])
                if key == 'coverage_proposal' and 'comparison_builder' in allowed:
                    st.caption('가입안 비교는 ' + APP_BY_ID['comparison_builder'].label + '에서 할 수 있습니다.')
                st.button('이용 준비 중', key='locked_'+key, disabled=True)
            return
        if app.external_app_key:
            from modules.shared.one_click_launch import launch_button
            with st.container(key='brand_external_'+key):
                launch_button(app.label+' ↗',key='brand_launch_'+key,disabled=_external_launch_context(app) is None,
                 issue_url=lambda:_external_launch_url(app,fresh=True),card={'title':app.label,'description':copy,'icon':icon})
        else:ui.card(app.label,copy,icon,'brand_tile_'+key,_navigate_once,(navigate,key))
    def grid(keys,suffix):
        with st.container(key='brand_grid_'+suffix,horizontal=True):
            for key in keys:
                if key in allowed:tile(key)
    if allowed.intersection(_HOME_TOPICS[0][4]):
        st.subheader('고객 상담')
        with st.container(key='brand_consult_wrap'):
            others = [key for key in _HOME_TOPICS[0][4] if key != 'analyzer' and key in allowed]
            if 'analyzer' in allowed:
                lead, rest = st.columns([1,2], gap='medium') if others else (st.container(), None)
                with lead, st.container(key='brand_feature_analysis'):
                    st.markdown('<div class="brand-feature-icon" aria-hidden="true">🛡️</div>',unsafe_allow_html=True)
                    st.subheader('보장 분석 도우미');st.caption(_HOME_SHORT_COPY['analyzer'])
                    _launch_widget(APP_BY_ID['analyzer'],'분석 시작 →',key='brand_analyze',primary=True,navigate=navigate)
                if others:
                    with rest:grid(others,'consult')
            else:
                grid(others,'consult')
    pairs = [topic for topic in _HOME_TOPICS[1:3] if allowed.intersection(topic[4])]
    if pairs:
        with st.container(key='brand_pair_wrap'):
            for col, topic in zip(st.columns(len(pairs),gap='medium'), pairs):
                with col:
                    st.subheader(topic[0]);grid(topic[4],topic[4][0])
    if allowed.intersection(_HOME_TOPICS[3][4]):
        st.subheader('자료·교육');grid(_HOME_TOPICS[3][4],'resources')

    # All menu widgets exist before any briefing work starts.
    if briefing_slot is not None:
        from modules.shell.home_briefing import summary_job
        from modules.shared.hwarang_auth import SupabaseConfig
        try:
            job = summary_job(SupabaseConfig.from_mapping(st.secrets))
        except Exception:
            job = None
        @st.fragment(parallel=True)
        def briefing_status():
            info, action = st.columns([4,1.2], vertical_alignment='center')
            headline = info.empty()
            detail_slot = info.empty()
            headline.markdown('**오늘의 뉴스 브리핑 · 게시 상태 확인 중**')
            detail_slot.caption('최신 공개 자료를 확인하고 있습니다.')
            with action:
                if _launch_widget(APP_BY_ID['briefing'], '브리핑 보기 →', key='brand_briefing_open', navigate=navigate):
                    st.rerun()  # Route changes must leave this status fragment.
            status, detail = '게시 상태 확인 지연', '브리핑센터에서 확인해 주세요.'
            if job is not None:
                try:
                    status, detail = job.result(timeout=20)
                except Exception:
                    pass
            if status == '게시 상태 확인 지연':
                if info.button('게시 상태 다시 확인', key='brand_retry_status'):
                    st.rerun()
            headline.markdown('**오늘의 뉴스 브리핑 · '+status+'**')
            detail_slot.caption(detail or '브리핑센터에서 자료를 확인하세요.')
        with briefing_slot:
            briefing_status()
