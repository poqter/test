"""HWARANG WORKSPACE entrypoint: unified account, registry, navigation, and dispatch."""
from __future__ import annotations

from pathlib import Path
import streamlit as st

from modules.shell.app_registry import APP_DEFINITIONS, USER_PERMISSIONS
from modules.shell.navigation import allowed_ids, dispatch, logout as clear_workspace_session, navigate, normalize_route
from modules.shared.hwarang_auth import HwarangAuthError, HwarangAuthService, SupabaseConfig, TemporaryPasswordRequired
from modules.shared.account_security import recovery_dialog, account_dialog, render_recovery_entry, render_temporary_change
from modules.shared.ui_components import inject_global_styles
from modules.shared.identity_state import reconcile_identity, clear_protected_state


def render_home(*args, **kwargs):
    from modules.shell.workspace_v2 import render_home as render
    return render(*args, **kwargs)


def render_sidebar(*args, **kwargs):
    from modules.shell.workspace_v2 import render_sidebar as render
    return render(*args, **kwargs)


def render_workbench(*args, **kwargs):
    from modules.shared.workbench import render_workbench as render
    return render(*args, **kwargs)


def restore_page_draft(*args, **kwargs):
    from modules.shared.workbench import restore_page_draft as render
    return render(*args, **kwargs)


def sidebar_default():
    agent=st.context.headers.get("User-Agent", "").lower()
    mobile=any(word in agent for word in ("android", "iphone", "ipad", "mobile"))
    return "collapsed" if mobile or st.query_params.get("view")=="mobile-calendar" else "expanded"


from modules.activity.entry_route import select_entry
select_entry()
calendar_entry = st.query_params.get("view") in ("my-calendar","mobile-calendar")
calculator_entry = not calendar_entry and (st.query_params.get("view") == "calculator" or (
    not st.query_params.get("view") and st.session_state.get("active_app") == "quick_calculators"))
calendar_icon = Path(__file__).parent / "modules/activity/calendar_view/pwa/calendar/brand-v2-192.png"
st.set_page_config(page_title="화랑 캘린더" if calendar_entry else "화랑 계산기" if calculator_entry else "화랑 WORKSPACE", page_icon=str(calendar_icon) if calendar_entry else str(Path(__file__).parent / "static/workspace-icon-192.png"), layout="wide", initial_sidebar_state=sidebar_default() if st.session_state.get("password_correct") and not calculator_entry else "collapsed")
st.set_option("client.toolbarMode", "minimal")
# Public release probe exposes code readiness only; no credentials, DB or AI calls.
if st.query_params.get("briefing_health") == "1":
    from modules.briefing.diagnostics import build_info
    release = build_info()
    st.code("HWARANG_BRIEFING_RELEASE=" + release['engine_version'] +
            ";READY=" + str(release['code_matches_release']).lower())
    import hashlib
    activity_files=("support_request.py","record_editor.py","manager_ui.py","weekly_review.py","read_state.py","center.py","redesign.py","manager.py","daily.py","daily_bridge.html","ux.py","contracts.py","calendar_view/index.html","mobile.py","kakao_settings.py","calendar_bridge.html","device.py","calendar_service.py","calendar_view/persistent.js","calendar_view/sync.js","calendar_view/realtime.js","calendar_view/host.js","calendar_view/search.js","workspace_calendar.py","../shell/workspace_v2.py","../shell/workspace_shell.css","../shell/workspace_install.html","../shell/home_briefing.py","../shared/workspace_design.css",
                    "../shared/workspace_design.py","../shared/workspace_tools.css","../shared/ui_components.py",
                    "../shared/workbench.py","../shared/one_click_launch.py","device_bridge/index.html","../consultation/silson_local/style.css",
                    "../consultation/product_compare/index.html","../consultation/product_compare/insurers.mjs",
                    "../consultation/product_compare/dictionary.mjs","../consultation/product_compare/grades.mjs",
                    "../consultation/product_compare/scope.mjs",
                    "../consultation/product_compare/style.css","../consultation/product_compare/app.mjs",
                    "../consultation/product_compare/catalog.mjs","../consultation/product_compare/classify.mjs",
                    "../consultation/product_compare/input.mjs","../consultation/product_compare/model.mjs",
                    "../consultation/product_compare/personal.mjs","../consultation/product_compare/xlsx.mjs",
                    "../consultation/product_compare/pdf.mjs",
                    "../resources/pdf_tools/style.css","../consultation/contracts_v13/view.html.in",
                    "../shared/maintenance.py","../shell/navigation.py","../shared/clean_design.py",
                    "../shell/workspace_install.py","../consultation/contracts_bridge/index.html",
                    "../shared/access_grid.py","../shared/access_grid/index.html","../shared/access_grid/style.css",
                    "../shared/access_grid/app.js","../calculators/comparison/deposit_vs_shortpay.py",
                    "../calculators/comparison/renewal_vs_nonrenewal.py","../resources/insurer_portal.py",
                    "../shared/access_console.py","../shared/admin_center_ui.py","../shared/permissions.py",
                    "../shared/launch_frontend/index.html","../../hwarang_academy/exams/frontend/style.css")
    activity_hash=hashlib.sha256(b"".join((Path(__file__).parent / "modules/activity" / name).read_bytes() for name in activity_files)).hexdigest()[:16]
    st.code("HWARANG_ACTIVITY_RELEASE="+activity_hash)
    org_files=("organization_picker.py","account_admin_ui.py","admin_center_ui.py","hwarang_auth.py")
    org_hash=hashlib.sha256(b"".join((Path(__file__).parent / "modules/shared" / name).read_bytes() for name in org_files)).hexdigest()[:16]
    st.code("HWARANG_ORGANIZATION_RELEASE="+org_hash)
    recovery_files = ("account_security.py", "account_recovery.py", "admin_center_ui.py", "hwarang_auth.py")
    st.code("HWARANG_RECOVERY_RELEASE=" + hashlib.sha256(b"".join(
        (Path(__file__).parent / "modules/shared" / name).read_bytes() for name in recovery_files)).hexdigest()[:16])
    # Confirm that the Linux process restarted, even if the checkout was updated in place.
    try:
        import os
        import time
        started = int(Path("/proc/self/stat").read_text().rsplit(")", 1)[1].split()[19])
        started_at = time.time() - time.clock_gettime(time.CLOCK_BOOTTIME) + started / os.sysconf("SC_CLK_TCK")
        st.code("HWARANG_RUNTIME_UTC=" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(started_at)))
    except (OSError, AttributeError, ValueError, IndexError):
        pass
    st.code("HWARANG_LOGIN_RELEASE="+hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:16])
    launch_files = ("shell/workspace_v2.py", "shell/home_briefing.py", "shared/hwarang_auth.py",
                    "shared/account_security.py", "activity/device.py", "consultation/analyzer.py",
                    "calculators/rule_metadata.py", "calculators/coverage/coverage_calculator_ui.py")
    st.code("HWARANG_STAFF_RELEASE=" + hashlib.sha256(b"".join(
        (Path(__file__).parent / "modules" / f).read_bytes() for f in launch_files)).hexdigest()[:16])
    if not calendar_entry and not calculator_entry:
        base = Path(__file__).parent / "modules/consultation"
        files = [base / "contracts_ocr.py", base / "contracts_bridge/index.html",
                 *sorted(f for f in (base / "contracts_v13").iterdir() if f.is_file())]
        st.code("HWARANG_CONTRACTS_RELEASE=" + hashlib.sha256(b"".join(f.read_bytes() for f in files)).hexdigest()[:16])
        analyzer_files = [base / name for name in (
            "analyzer.py", "coverage_downloads.py", "coverage_signature.py",
            "coverage_customer_brief.py", "coverage_logos.py", "coverage_payments.py",
            "analyzer_pdf.py", "analyzer_exports.py",
        )]
        analyzer_files.append(Path(__file__).parent / "assets/hanwha_life_lab.png")
        analyzer_files.extend(sorted((Path(__file__).parent / "assets/insurer_logos").glob("*.png")))
        analyzer_hash = hashlib.sha256(b"".join(f.read_bytes() for f in analyzer_files)).hexdigest()[:16]
        st.code("HWARANG_ANALYZER_RELEASE=" + analyzer_hash)
        # Include the thumbnail and type assets in the print release check.
        assets = Path(__file__).parent / "assets"
        portfolio_files = [base / name for name in (
            "signature_art.py", "customer_portfolio.py", "customer_portfolio_ui.py",
            "certificate_package.py", "analyzer.py", "analyzer_pdf.py",
            "analyzer_pdf_ui.py", "analyzer_exports.py", "coverage_brief_values.py",
        )]
        portfolio_files.extend(assets / "portfolio" / (key + ".png") for key in "ABCD")
        portfolio_files.extend(assets / "fonts/signature" / (key + ".ttf") for key in "DFSJT")
        portfolio_hash = hashlib.sha256(b"".join(f.read_bytes() for f in portfolio_files)).hexdigest()[:16]
        st.code("HWARANG_PORTFOLIO_RELEASE=" + portfolio_hash)
    from modules.shared.build_info import BUILD_ID
    st.code("HWARANG_UI_RELEASE=" + BUILD_ID)
    if calculator_entry:
        st.code("HWARANG_CALCULATOR_ENTRY=workspace")
    from modules.shared.operations import release_id as operations_release_id
    st.code("HWARANG_OPERATIONS_RELEASE=" + operations_release_id())
    st.stop()
if not calendar_entry and not calculator_entry:
    from modules.shell.workspace_install import setup as setup_workspace_install
    setup_workspace_install()
inject_global_styles()
from modules.shared.workspace_design import apply_workspace_design
apply_workspace_design()

NOTICE = {
    "date": "2026.12.29",
    "title": "새 홈에서 업무 찾기",
    "items": [
        "권한이 있는 업무가 홈 상단에 표시됩니다. 이관 DB정리는 상품자료 비교 옆에서 바로 열 수 있습니다.",
        "종합 계산기 센터는 보험 비교 · 계산에서 열거나 왼쪽 메뉴에서 검색하세요.",
        "보장 분석 도우미에서 ‘가상 예시로 연습하기’를 켜면 고객 자료 없이 결과를 볼 수 있습니다.",
        "오늘의 뉴스 브리핑에서 분야별 게시 날짜를 확인하고, 고객에게 공유하기 전에 미리보기를 열어 주세요.",
        "계산 결과를 전달할 때 적용 연도와 입력 단위를 확인해 주세요.",
        "비밀번호를 잊었다면 로그인 화면에서 비밀번호 찾기를 선택하세요.",
    ],
    "important": "비밀번호는 내 계정에서 변경하고, 잊었을 때는 로그인 화면에서 이메일로 재설정할 수 있습니다.",
    "contact_url": "https://open.kakao.com/o/sFxdv4Rf",
}


# Do not retain authentication instances across module reloads during deployment.
def auth_service() -> HwarangAuthService:
    return HwarangAuthService(SupabaseConfig.from_mapping(st.secrets))


def initialize_state() -> None:
    st.session_state.setdefault("password_correct", False)
    st.session_state.setdefault("login_user", None)  # current WORKSPACE permission bridge
    st.session_state.setdefault("login_profile", None)
    st.session_state.setdefault("hwarang_auth", None)
    st.session_state.setdefault("active_app", "home")
    st.session_state.setdefault("hw_app_access", {})
    st.session_state.setdefault("hw_feature_permissions", set())
    st.session_state.setdefault("hw_platform_session_id", None)
    st.session_state.setdefault("hw_admin_center_open", False)
    st.session_state.setdefault("hw_admin_center_page", "dashboard")


def _set_authenticated(auth: HwarangAuthService, state: dict) -> None:
    reconcile_identity(st.session_state, st.session_state.get("hwarang_auth"), state)
    st.session_state.pop("calendar_view_scope", None)
    st.session_state.pop("calendar_view_label", None)
    profile = dict(state.get("profile") or {})
    st.session_state["hwarang_auth"] = state
    st.session_state["login_profile"] = profile
    st.session_state["password_correct"] = True
    st.session_state["login_user"] = auth.workspace_permission_role(profile)
    st.session_state["hw_app_access"] = dict(state.get("app_access") or {})
    st.session_state["hw_feature_permissions"] = set(state.get("feature_permissions") or ())
    st.session_state["active_app"] = "home"

    # Login telemetry is intentionally minimal: the post-auth RPC records only
    # LOGIN_SUCCESS and profiles.last_login_at. Migration 17 returns no platform
    # presence-session id; older databases may still return one and are tolerated.
    st.session_state["hw_platform_session_id"] = (
        str(state.get("platform_session_id") or "").strip() or None
    )

    for key in ("hw_signup_branches", "hw_signup_verified_code", "hw_signup_manager_candidates"):
        st.session_state.pop(key, None)


@st.dialog("HWARANG 회원가입", width="large")
def render_signup_dialog(auth: HwarangAuthService) -> None:
    st.caption("가입코드 확인 → 직책과 소속 선택 → 계정 등록 순서로 진행합니다.")
    verify_col, button_col = st.columns([1, 0.34], gap="small", vertical_alignment="bottom")
    with verify_col:
        join_code = st.text_input("가입코드", placeholder="가입코드", key="hw_signup_code")
    with button_col:
        verify = st.button("가입코드 확인", type="secondary", use_container_width=True, key="hw_signup_verify")

    from modules.shared.self_affiliation import clear_signup_manager_cache, signup_manager_candidates
    if join_code.strip() != str(st.session_state.get("hw_signup_verified_code") or ""):
        clear_signup_manager_cache(st.session_state)
        st.session_state.pop("hw_signup_branches", None)
        st.session_state.pop("hw_signup_verified_code", None)
    if verify:
        clear_signup_manager_cache(st.session_state)
        try:
            branches = auth.signup_affiliations(join_code)
            if not branches:
                raise HwarangAuthError("가입코드를 확인해 주세요.")
            st.session_state["hw_signup_branches"] = branches
            st.session_state["hw_signup_verified_code"] = join_code.strip()
            st.success("가입코드가 확인되었습니다. 소속을 선택해 가입을 완료해 주세요.")
        except HwarangAuthError as exc:
            st.session_state.pop("hw_signup_branches", None)
            st.session_state.pop("hw_signup_verified_code", None)
            st.error(str(exc))

    branches = st.session_state.get("hw_signup_branches") or []
    verified_code = str(st.session_state.get("hw_signup_verified_code") or "")
    if not branches:
        return

    from modules.shared.self_affiliation import SIGNUP_POSITIONS, eligible_units, manager_fields
    position_code = st.selectbox("직책", list(SIGNUP_POSITIONS),
        format_func=SIGNUP_POSITIONS.get, key="hw_signup_position")
    choices = eligible_units(branches, position_code)
    if not choices:
        clear_signup_manager_cache(st.session_state)
        st.info("이 가입코드로 선택할 수 있는 소속이 없습니다. 다른 직책 또는 가입코드를 확인해 주세요.")
        return
    labels = {b["organization_code"]: f"{b.get('parent_name') or '화랑'} · {b['organization_name']}" for b in choices}
    org_code = st.selectbox("소속", list(labels), format_func=labels.get, key="hw_signup_org_"+position_code)
    try:
        people = signup_manager_candidates(auth, st.session_state, verified_code, org_code, position_code)
    except HwarangAuthError as exc:
        st.error(str(exc)); return
    managers = manager_fields(people, key="hw_signup_manager_"+org_code+"_"+position_code)
    st.caption("아이디는 영문·숫자·점·밑줄·하이픈 중 3~32자, 비밀번호는 영문과 숫자를 포함해 8자 이상 입력해 주세요.")
    with st.form("hw_signup_form", clear_on_submit=False):
        login_id = st.text_input("아이디", placeholder="")
        password = st.text_input("비밀번호", type="password", placeholder="")
        password_confirm = st.text_input("비밀번호 확인", type="password", placeholder="비밀번호 확인")
        display_name = st.text_input("이름", placeholder="이름")
        email = st.text_input("이메일", placeholder="비밀번호를 재설정할 때 받을 주소", autocomplete="email")
        submitted = st.form_submit_button("회원가입", type="primary", use_container_width=True)

    if submitted:
        if not login_id.strip() or not display_name.strip() or not email.strip():
            st.error("아이디와 이름, 이메일을 모두 입력해 주세요.")
            return
        if password != password_confirm:
            st.error("비밀번호 확인이 일치하지 않습니다.")
            return
        try:
            state = auth.sign_up(
                login_id=login_id,
                password=password,
                display_name=display_name,
                email=email,
                join_code=verified_code,
                organization_code=org_code,
                position_code=position_code,
                **managers,
            )
            _set_authenticated(auth, state)
            st.success("가입이 완료되었습니다.")
            st.rerun()
        except HwarangAuthError as exc:
            st.error(str(exc))


def submit_login(auth, login_id, password, remember, feedback):
    try:
        if feedback is not None:
            feedback.info("로그인 중…")
        identity = auth.sign_in(login_id, password)
        if feedback is not None:
            feedback.info("로그인 완료 · 화면을 준비하고 있습니다…")
        if remember:
            from modules.activity.device import enroll
            enroll(auth, identity)
        _set_authenticated(auth, identity)
        return True
    except TemporaryPasswordRequired as exc:
        clear_protected_state(st.session_state)
        st.session_state["hw_temporary_change"] = exc.challenge
        return True
    except RuntimeError as exc:
        # Streamlit hot reload can leave a previous class generation in an
        # existing session. Match only our user-safe authentication exception;
        # unrelated programming errors must still surface for diagnosis.
        cls=type(exc)
        if not isinstance(exc,HwarangAuthError) and not (
            cls.__module__=="modules.shared.hwarang_auth" and cls.__name__=="HwarangAuthError"
        ):
            raise
        feedback.error(str(exc))
        return False


def render_calendar_login(auth):
    st.image(str(calendar_icon), width=64)
    st.header("화랑 캘린더")
    with st.form("calendar_sign_in"):
        login_id = st.text_input("WORKSPACE 아이디", autocomplete="username")
        password = st.text_input("비밀번호", type="password", autocomplete="current-password")
        remember = st.checkbox("이 개인 기기에서 30일간 로그인 유지")
        submitted = st.form_submit_button("캘린더 로그인", type="primary", use_container_width=True)
    return submitted and submit_login(auth, login_id, password, remember, st.empty())


def render_login(auth: HwarangAuthService) -> bool:
    if st.session_state.get("hwarang_auth") and st.session_state.get("password_correct"):
        return True
    st.markdown('<div class="hw-auth-bg ws-entry" aria-hidden="true"></div>', unsafe_allow_html=True)
    with st.container(key="hw_auth_shell"):
        st.markdown('<div class="hw-auth-brand"><span>H</span> 화랑 <strong>WORKSPACE</strong></div>', unsafe_allow_html=True)
        copy_col, login_col = st.columns([1.18, 1], gap="large", vertical_alignment="center")
        with copy_col:
            st.markdown("""<div class="hw-auth-copy"><span>HWARANG WORKSPACE</span>
            <h1>보험 업무를 한곳에.</h1>
            <p>보장 분석부터 상품 비교, 보험료 계산까지.</p><i></i></div>""", unsafe_allow_html=True)
        with login_col:
            with st.container(key="hw_auth_card"):
                st.markdown('<div class="hw-auth-card-heading"><small>WELCOME BACK</small><h2>로그인</h2></div>', unsafe_allow_html=True)
                with st.form("login_form", clear_on_submit=False):
                    login_id = st.text_input("아이디", placeholder="", autocomplete="username")
                    password = st.text_input("비밀번호", type="password", placeholder="", autocomplete="current-password")
                    remember = st.checkbox("이 개인 기기에서 30일간 로그인 유지", value=False)
                    submitted = st.form_submit_button("로그인", type="primary", use_container_width=True)
                login_feedback = st.empty()
                with st.container(key="hw_auth_secondary", horizontal=True):
                    if st.button("회원가입", key="hw_open_signup", type="tertiary"):
                        render_signup_dialog(auth)
                    if st.button("비밀번호 찾기", key="hw_open_recovery", type="tertiary"):
                        recovery_dialog(auth)
                st.markdown(
                    f'<div class="hw-auth-help"><span>로그인에 문제가 있나요?</span>'
                    f'<a href="{NOTICE["contact_url"]}" target="_blank" rel="noopener noreferrer">문의하기 ↗</a></div>',
                    unsafe_allow_html=True,
                )
            if submitted:
                return submit_login(auth, login_id, password, remember, login_feedback)
        st.markdown('<div class="hw-auth-footer">Planned &amp; Built by 박병선 팀장</div>', unsafe_allow_html=True)
    return False


def allowed_app_ids() -> list[str]:
    """Compatibility wrapper retained for existing checks."""
    return allowed_ids(st.session_state.get("login_user"))


def workspace_logout() -> None:
    state = st.session_state.get("hwarang_auth")
    auth = auth_service()
    try:
        from modules.activity.device import revoke
        revoke(auth)
        auth.sign_out(state)
    except HwarangAuthError as exc:
        st.error("로그아웃을 완료하지 못했습니다. 다시 시도해 주세요. "+str(exc))
        return

    # Normal-user telemetry is login-only. Streamlit supplies the callback rerun.
    clear_workspace_session(state=st.session_state, rerun=lambda: None)
    st.session_state["device_action"] = "clear"
    st.session_state["hw_platform_session_id"] = None
    st.session_state["hw_admin_center_open"] = False
    st.session_state["hw_admin_center_page"] = "dashboard"


def _open_admin_center() -> None:
    st.session_state["hw_admin_center_open"] = True
    st.session_state["hw_admin_center_page"] = "dashboard"


def refresh_authenticated(auth):
    """Revalidate even on fragment-only interactions before using cached permissions."""
    from modules.activity import device
    state = st.session_state.get("hwarang_auth")
    if not state:
        raise HwarangAuthError("다시 로그인해 주세요.")
    previous_token = state.get("refresh_token")
    previous_state = state
    state = auth.refresh(state)
    # This reader keeps no document state on the server. A change to its grant
    # alone must not discard unsaved work in a different tool. All other identity
    # fields still go through the normal session isolation check.
    changed_codes = set(previous_state.get("feature_permissions") or ()) ^ set(state.get("feature_permissions") or ())
    reader_only = changed_codes == {"workspace.contract_image_excel"}
    if reader_only:
        previous_state = dict(previous_state, feature_permissions=state.get("feature_permissions"))
    identity_changed = reconcile_identity(st.session_state, previous_state, state)
    if reader_only and not identity_changed:
        if "ws_allowed_ids" in st.session_state:
            st.session_state["ws_allowed_ids"] = [key for key in st.session_state["ws_allowed_ids"]
                                                  if key != "contract_image_excel"]
        if st.session_state.get("active_app") == "contract_image_excel":
            st.session_state["active_app"] = "home"
            identity_changed = True
    # Retain a rotated token even if persisting the device copy temporarily fails.
    st.session_state["hwarang_auth"] = state
    # Periodic profile revalidation can change role/organization while
    # the user is signed in. Keep the UI and permission bridge in sync.
    refreshed_profile = dict(state.get("profile") or {})
    if refreshed_profile:
        st.session_state["login_profile"] = refreshed_profile
        st.session_state["login_user"] = auth.workspace_permission_role(refreshed_profile)
        st.session_state["hw_app_access"] = dict(state.get("app_access") or {})
        st.session_state["hw_feature_permissions"] = set(state.get("feature_permissions") or ())
    st.session_state["password_correct"] = True
    if st.session_state.get("device_handle") and previous_token != state.get("refresh_token"):
        st.session_state['device_rotation_pending'] = True
    if st.session_state.get("device_handle") and st.session_state.get('device_rotation_pending'):
        device.save_rotation(auth,st.session_state["device_handle"],state)
        st.session_state.pop('device_rotation_pending',None)
    return identity_changed


@st.fragment
def render_task_content(active, permission_role, permitted):
    # Input changes rerun the active tool, keeping the shell/sidebar mounted.
    try:
        changed = refresh_authenticated(auth_service())
    except HwarangAuthError:
        st.rerun()  # Full auth gate handles retry versus permanent revocation.
    if changed:
        st.session_state["password_correct"] = True
        st.rerun()
    dispatch(active, role=st.session_state.get("login_user"), allowed=allowed_ids(st.session_state.get("login_user")))


def _leave_calculator():
    from modules.calculators.entry_view import remove_param
    for key in ("view", "search", "calc", "single"):
        remove_param(key)
    navigate("home", state=st.session_state)


def _calculator_tab_url(calculator_id):
    """New tab uses a fresh protected Workspace session, never URL credentials."""
    from urllib.parse import urlencode
    auth = auth_service()
    try:
        if refresh_authenticated(auth):
            return ""
        identity = st.session_state.get("hwarang_auth") or {}
        profile = identity.get("profile") or {}
        access = identity.get("app_access") or {}
        if not (profile.get("id") and profile.get("is_active") and access.get("workspace") and access.get("calculator")):
            return ""
        query = urlencode({"view": "calculator", "calc": calculator_id, "single": "1"})
        return auth.create_launch_ticket(user_id=str(profile["id"]), target_app="workspace",
                                         target_url="https://hwarang-workspace.streamlit.app/?" + query)
    except HwarangAuthError:
        return ""


@st.fragment
def _calculator_content(*, isolated=False, fixed_name=None):
    try:
        if refresh_authenticated(auth_service()):
            st.rerun()
    except HwarangAuthError:
        st.rerun()
    if "quick_calculators" not in allowed_app_ids():
        st.rerun()
    from modules.calculators.entry_view import check_shell_selection
    from modules.calculators.hwarang_calculator_center import run
    check_shell_selection(isolated)
    run(isolated=isolated, fixed_name=fixed_name, workspace_launch=_calculator_tab_url)


def _render_calculator_entry(permitted):
    single = st.query_params.get("single") == "1"
    if "quick_calculators" not in permitted:
        st.error("종합 계산기 센터 이용 권한이 없습니다.")
        if not single:
            st.button("← WORKSPACE 홈", key="hw_calc_denied_home", on_click=_leave_calculator)
        return
    from modules.shared.maintenance import guard
    if guard("quick_calculators"):
        return
    if st.query_params.get("view") != "calculator":
        st.query_params["view"] = "calculator"
    st.session_state["active_app"] = "quick_calculators"
    mode = st.session_state.get("hw.ui.target_mode") or {}
    if mode.get("page") == "quick_calculators":
        st.session_state.pop("hw.ui.target_mode", None)
        search = {"보험나이·상령일": "상령일", "소득상실·비상자금": "비상자금"}.get(mode.get("mode"))
        if search:
            st.session_state.pop("hwcalc_open", None)
            st.session_state.pop("hwcalc_selected", None)
            st.query_params["search"] = search
    from modules.calculators.entry_view import render
    render(_calculator_content, single=single, profile=st.session_state.get("login_profile"),
           return_home=_leave_calculator)


def _public_or_recovery_entry(auth):
    if st.query_params.get("briefing"):
        from modules.briefing.repository import BriefingRepository, BriefingRepositoryError
        from modules.briefing.display import render_public_entry
        try:
            if render_public_entry(BriefingRepository(auth.config.url, auth.config.secret_key)):
                st.stop()
        except BriefingRepositoryError:
            st.error("공유 브리핑을 확인하지 못했습니다. 잠시 후 다시 열어 주세요.")
            st.stop()

    if render_recovery_entry(auth):
        st.stop()


def _authenticate_entry(auth):
    from modules.activity.runtime_metrics import measure
    if st.session_state.get("hw_temporary_change"):
        render_temporary_change(auth)
        st.stop()
    if st.query_params.get("launch"):
        from modules.activity.launch import accept_launch
        ticket = str(st.query_params["launch"])
        del st.query_params["launch"]
        try:
            _set_authenticated(auth, accept_launch(auth, ticket, st.session_state.get("hwarang_auth"), calendar=bool(st.session_state.get("_calendar_deployment"))))
        except HwarangAuthError as exc:
            st.session_state["calendar_launch_error"] = str(exc)
    from modules.activity import device
    try:
        calendar_login = st.query_params.get("view") == "mobile-calendar"
        with measure("device_restore"):
            device.synchronize(auth, _set_authenticated, calendar_login)
        if calendar_login and st.session_state.get("device_check_pending"):
            st.caption("캘린더를 불러오는 중…")
            st.stop()
    except HwarangAuthError as exc:
        st.error(str(exc))
        st.stop()
    if st.session_state.get("calendar_launch_error"):
        st.warning(st.session_state.pop("calendar_launch_error"))
    flash = st.session_state.get("hw_account_flash", "")
    state = st.session_state.get("hwarang_auth")
    if state:
        try:
            with measure("identity_refresh"):
                identity_changed = refresh_authenticated(auth)
            if identity_changed:
                st.session_state["password_correct"] = True
                st.rerun()
        except HwarangAuthError as exc:
            if exc.code == "transport_error" or exc.status == 429 or (exc.status or 0) >= 500:
                st.warning("계정 연결을 확인하지 못했습니다. 작성 내용은 보존되어 있습니다.")
                if st.button("계정 연결 다시 확인", key="hw_auth_retry"):
                    st.rerun()
                st.stop()
            clear_protected_state(st.session_state)
            st.session_state["device_action"] = "clear"
            st.warning("로그인 시간이 만료되었거나 계정 권한이 변경되었습니다. 다시 로그인해 주세요.")

    # Keep the authentication screen at one stable delta path, including the
    # one-time password-change notice. Explicitly remove it before rendering
    # the workspace so interrupted reruns cannot leave a stale login container.
    login_slot = st.empty()
    if not (st.session_state.get("hwarang_auth") and st.session_state.get("password_correct")):
        with login_slot.container():
            # Reserve the notice position on every login render. Removing the
            # password-change notice on submit shifts the entire auth shell
            # while sign_in waits for the server, leaving stale child blocks.
            notice_slot = st.empty()
            if flash:
                notice_slot.success(flash)
            login_screen = render_calendar_login if st.query_params.get("view") == "mobile-calendar" else render_login
            if not login_screen(auth):
                st.stop()
        # Clear before requesting another run, not only after it starts.
        login_slot.empty()
        st.session_state.pop("hw_account_flash", None)
        st.rerun()
    login_slot.empty()


def _render_authorized_workspace(auth):
    # A narrow desktop window has a desktop user agent too. Start Calculator
    # collapsed so its sidebar cannot cover the catalog or input form.
    st.set_page_config(initial_sidebar_state="collapsed" if calculator_entry else sidebar_default())
    permission_role = st.session_state.get("login_user")
    permitted = allowed_ids(permission_role)
    st.session_state["ws_allowed_ids"] = permitted
    if st.query_params.get("view") == "mobile-calendar":
        if "sales_activity" not in permitted:
            st.error("영업활동 관리 이용 권한을 확인해 주세요.")
            st.stop()
        st.session_state["sales_workspace_host_enabled"] = False
        from modules.activity.mobile import run as render_mobile_workspace
        try:
            render_mobile_workspace(workspace_logout)
        except HwarangAuthError as exc:
            st.error("요청을 완료하지 못했습니다. 입력 내용은 유지됩니다. "+str(exc))
        st.stop()
    if st.query_params.get("view") == "my-calendar" and not st.session_state.get("sales_shortcut_opened"):
        st.session_state["active_app"] = "sales_activity"
        st.session_state["sales_shortcut_opened"] = True
    active = normalize_route(st.session_state.get("active_app"), permission_role, allowed=permitted)
    st.session_state["active_app"] = active

    if not calendar_entry and (st.query_params.get("view") == "calculator" or active == "quick_calculators"):
        _render_calculator_entry(permitted)
        return

    profile = st.session_state.get("login_profile") or {}
    is_super_admin = profile.get("role") == "super_admin"
    admin_center_open = bool(st.session_state.get("hw_admin_center_open")) and is_super_admin

    # Administrator Center is a dedicated console. Read-only navigation is not activity telemetry.
    if admin_center_open:
        from modules.shared.admin_center_ui import (
            render as render_admin_center,
            render_sidebar as render_admin_sidebar,
        )

        if st.session_state.get("device_restored"):
            with st.form("sales_admin_verify"):
                pwd = st.text_input("관리자 센터 이용을 위해 비밀번호를 확인해 주세요.", type="password")
                verify = st.form_submit_button("재인증")
            if verify:
                try:
                    auth.sign_in(profile["login_id"],pwd)
                    st.session_state["device_restored"] = False
                    st.rerun()
                except HwarangAuthError as exc:
                    st.error(str(exc))
            if st.button("홈으로"):
                st.session_state["hw_admin_center_open"] = False
                st.rerun()
            return
        render_admin_sidebar()
        render_admin_center(auth)
        return


    render_sidebar(permitted, navigate, workspace_logout, NOTICE)
    with st.sidebar:
        if active == "sales_activity":
            from modules.activity.view_scope import render_settings
            render_settings("workspace")
            from modules.activity.kakao_settings import render_admin_entry, render_entry as render_kakao_entry
            render_kakao_entry("workspace")
            render_admin_entry(is_super_admin)
        if st.button("내 계정 · 비밀번호 변경", key="hw_my_account", icon=":material/account_circle:", use_container_width=True):
            account_dialog(auth)
        st.caption("WORKSPACE 4.5")
        if is_super_admin:
            st.button("관리자 센터 →", key="hw_open_admin_center", icon=":material/admin_panel_settings:", use_container_width=True,
                      on_click=_open_admin_center)

    # Keep legacy embedded sessions working; the home now opens the separate app.
    host_slot = st.container(key="sales_calendar_host")
    hosted = "sales_activity" in permitted and active == "sales_activity"
    st.session_state["sales_workspace_host_enabled"] = hosted
    st.session_state.pop("sales_host_args", None)
    st.session_state.pop("sales_host_error", None)
    from modules.shell.page_slot import page_slot
    try:
        with st.container(key="hw_workspace_body"):
            with page_slot(active):
                if active == "home":
                    render_home(permitted, navigate, NOTICE)
                else:
                    restore_page_draft(active)
                    with st.container(key="hw_task_page"):
                        st.markdown('<div class="hw-task-marker" aria-hidden="true"></div>', unsafe_allow_html=True)
                        render_workbench(active, permitted, navigate)
                        with st.container(key="ws_tool_body"):
                            if active == "sales_activity":
                                dispatch(active, role=permission_role, allowed=permitted)
                            else:
                                render_task_content(active, permission_role, permitted)
    finally:
        if hosted:
            from modules.activity.workspace_calendar import render as render_calendar_host
            args = st.session_state.get("sales_host_args")
            with host_slot:
                render_calendar_host(active == "sales_activity" and st.session_state.get("sales_menu", "캘린더") == "캘린더", args)


def main() -> None:
    initialize_state()
    try:
        auth = auth_service()
    except HwarangAuthError as exc:
        st.error(str(exc))
        st.info("Streamlit Secrets에서 SUPABASE_URL / SUPABASE_PUBLISHABLE_KEY / SUPABASE_SECRET_KEY를 확인해 주세요.")
        return

    _public_or_recovery_entry(auth)
    _authenticate_entry(auth)

    _render_authorized_workspace(auth)


if __name__ == "__main__":
    main()
