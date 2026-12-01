"""Protected, separately deployed entrypoint for HWARANG CALCULATOR."""
# Deployment: hwarang-2026.11.09-validated-fixes-2
from __future__ import annotations

import html
import streamlit as st

from modules.calculators import entry_view
from modules.shared.external_apps import workspace_url
from modules.shared.hwarang_auth import HwarangAuthError, HwarangAuthService, SupabaseConfig
from modules.shared.ui_components import inject_global_styles

st.set_page_config(
    page_title="종합 계산기 센터 (88개) | 화랑",
    page_icon="🧮",
    layout="wide",
    initial_sidebar_state="auto",
)
st.set_option("client.toolbarMode", "minimal")

if st.query_params.get("stability_health") == "1":
    from modules.shared.build_info import BUILD_ID
    st.code("HWARANG_UI_RELEASE=" + BUILD_ID)
    st.stop()


@st.cache_resource(show_spinner=False)
def auth_service() -> HwarangAuthService:
    return HwarangAuthService(SupabaseConfig.from_mapping(st.secrets))


def _render_workspace_gate(message: str | None = None) -> None:
    inject_global_styles()
    st.markdown('<div class="hw-auth-bg" aria-hidden="true"></div>', unsafe_allow_html=True)
    st.markdown(
        """
        <style>
        [data-testid="stSidebar"],[data-testid="stSidebarCollapsedControl"],[data-testid="stExpandSidebarButton"]{display:none!important}
        [data-testid="stMainBlockContainer"]{max-width:980px!important;padding-top:50px!important}
        .calc-gate{padding:44px 46px;border:1px solid #d6e3ef;border-radius:24px;background:linear-gradient(135deg,#fff,#edf5fc);box-shadow:0 18px 48px rgba(20,57,87,.08)}
        .calc-gate h1{margin:10px 0 12px;color:#153451;font-size:42px;letter-spacing:-.05em}.calc-gate p{color:#5f768c;line-height:1.75}.calc-gate small{color:#6688a8;font-weight:800;letter-spacing:.12em}.calc-gate b{color:#2468b0}
        .calc-gate-note{margin:16px 0;padding:13px 15px;border:1px solid #dbe6ef;border-radius:12px;background:#fff;color:#60788e}
        </style>
        <section class="calc-gate"><small>HWARANG PLATFORM</small><h1>CALCULATOR는<br><b>HWARANG WORKSPACE에서 시작됩니다.</b></h1><p>WORKSPACE에서 로그인한 뒤 CALCULATOR를 열어 주세요. 별도의 CALCULATOR 로그인은 필요하지 않습니다.</p></section>
        """,
        unsafe_allow_html=True,
    )
    if message:
        st.markdown(f'<div class="calc-gate-note">{html.escape(message)}</div>', unsafe_allow_html=True)
    target = workspace_url()
    if target:
        st.link_button("HWARANG WORKSPACE로 이동 →", target, type="primary", use_container_width=True)
    else:
        st.info("CALCULATOR 앱의 Streamlit Secrets에 external_apps.workspace_url을 설정해 주세요.")
    st.caption("Planned & Built by 박병선 팀장")


def _consume_workspace_launch(auth: HwarangAuthService) -> dict | None:
    from modules.shared.identity_state import reconcile_identity, clear_protected_state
    state = st.session_state.get("_hwarang_calculator_identity")
    previous = state
    raw = str(st.query_params.get("launch") or "")
    if raw:
        try:
            state = auth.consume_launch_ticket(raw, "calculator")
        except HwarangAuthError as exc:
            entry_view.remove_param("launch")
            _render_workspace_gate(str(exc))
            st.stop()
        st.session_state["_hwarang_calculator_identity"] = state
        entry_view.remove_param("launch")
    if not state:
        return None
    try:
        state = auth.refresh_launch_identity(state, "calculator")
    except HwarangAuthError as exc:
        if exc.code != "transport_error" and exc.status != 429 and (exc.status or 0) < 500:
            clear_protected_state(st.session_state)
        _render_workspace_gate(str(exc))
        st.stop()
    changed = reconcile_identity(st.session_state, previous, state)
    st.session_state["_hwarang_calculator_identity"] = state
    st.session_state["hw_feature_permissions"] = set(state.get("feature_permissions") or ())
    st.session_state["hw_app_access"] = dict(state.get("app_access") or {})
    if changed:
        st.rerun()
    return state


@st.fragment
def render_calculator_content(*, isolated=False, fixed_name=None):
    entry_view.check_shell_selection(isolated)
    # Keep authorization current even when only the calculator reruns.
    if not _consume_workspace_launch(auth_service()):
        st.stop()
    from modules.calculators.calculator_center import run
    run(isolated=isolated, fixed_name=fixed_name)


def main() -> None:
    try:
        auth = auth_service()
    except HwarangAuthError as exc:
        _render_workspace_gate(str(exc))
        return

    identity = _consume_workspace_launch(auth)
    if not identity:
        _render_workspace_gate()
        return

    inject_global_styles()
    single = str(st.query_params.get("view") or "").casefold() in {"single", "standalone", "isolated"}
    entry_view.render(render_calculator_content, single=single, profile=identity.get("profile"))


if __name__ == "__main__":
    main()
