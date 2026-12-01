"""One calculator presentation for Workspace and the temporary legacy deployment."""
from collections.abc import Callable

import streamlit as st

from modules.calculators.calculator_shell import render_sidebar
from modules.calculators.calculator_theme import apply as apply_theme
from modules.calculators.hwarang_calculator_center import ITEMS, ITEM_IDS
from modules.shared.build_info import BUILD_ID


def remove_param(key):
    if key in st.query_params:
        del st.query_params[key]


def select_request(*, single: bool) -> str | None:
    value = str(st.query_params.get("calc") or "")
    selected = value if value in ITEMS else ITEM_IDS.get(value)
    if not selected:
        remove_param("calc")
        st.session_state.pop("hw.calculator.last_deep_link", None)
        return None
    if single or st.session_state.get("hw.calculator.last_deep_link") != value:
        st.session_state["hw.calculator.last_deep_link"] = value
        for key in ("hwcalc_open", "hwcalc_selected", "hwcalc_catalog_last"):
            st.session_state[key] = selected
    return selected


def render(content: Callable, *, single: bool = False, profile=None, return_home=None):
    selected = select_request(single=single)
    search = str(st.query_params.get("search") or "")[:120]
    if search and not single and not selected:
        st.session_state["hwcalc_catalog_query"] = search
        st.session_state["hwcalc_search"] = search
        remove_param("search")

    apply_theme()
    st.markdown('<div class="hw-calculator-standalone" aria-hidden="true"></div>', unsafe_allow_html=True)
    st.session_state["hwcalc_isolated_single"] = single
    if single:
        st.markdown('<div class="hw-auth-bg hw-calc-isolated-marker" aria-hidden="true"></div>', unsafe_allow_html=True)
        with st.container(key="hw_calc_isolated_shell"):
            st.markdown('<div class="hw-calc-isolated-brand"><span>H</span><div><strong>화랑</strong><small>CALCULATOR</small></div></div>', unsafe_allow_html=True)
            if selected:
                content(isolated=True, fixed_name=selected)
            else:
                st.error("유효한 계산기 링크가 아닙니다. 계산기 센터에서 다시 열어주세요.")
            st.markdown(f'<div class="hw-calc-isolated-footer">Planned &amp; Built by 박병선 팀장 · {BUILD_ID}</div>', unsafe_allow_html=True)
        return

    if return_home:
        st.button("← WORKSPACE 홈", key="hw_calc_workspace_home", on_click=return_home)
    render_sidebar(profile=profile)
    st.session_state["hwcalc_shell_selection"] = st.session_state.get("hwcalc_open")
    with st.container(key="hw_calc_shell"):
        content()


def check_shell_selection(isolated):
    if not isolated and st.session_state.get("hwcalc_shell_selection") != st.session_state.get("hwcalc_open"):
        st.rerun()
