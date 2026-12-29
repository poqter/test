"""Common page frame and compatibility adapters for legacy drafts."""
from __future__ import annotations

import streamlit as st

from modules.shell.app_registry import APP_BY_ID
from modules.shared.session_store import get_result, input_revision, reset_all_work, reset_page, restore_legacy_draft, save_legacy_draft






def restore_page_draft(page: str) -> None:
    if st.session_state.get("_wb_reset_pending_page") == page:
        # Clear at the start of the full rerun, before this page registers widgets.
        st.session_state.pop("_wb_reset_pending_page", None)
        reset_page(page)
    restore_legacy_draft(page)


@st.dialog("이 도구만 초기화")
def reset_page_dialog(page: str) -> None:
    st.write("현재 도구에서 연결된 입력·계산 결과·업로드 참조를 비우고 현재 화면에서 새 작업을 시작합니다. 다른 도구와 로그인 상태는 유지됩니다.")
    st.caption("입력값은 처음 실행했을 때의 기본값으로 돌아갑니다. 필요한 결과는 먼저 내려받으세요.")
    if st.button("이 도구만 초기화", type="primary", key="wb_reset_confirm"):
        _reset_page_in_place(page)
        # Dialog interactions rerun only the fragment; redraw the entire app.
        st.rerun(scope="app")


@st.dialog("전체 작업 초기화")
def reset_all_dialog() -> None:
    st.write("모든 도구의 입력·계산 결과·업로드 참조를 초기화합니다. 로그인 상태는 유지됩니다.")
    if st.button("전체 작업 초기화", type="primary", key="wb_reset_all_confirm"):
        _reset_all_and_home()
        st.rerun(scope="app")


def _reset_page_in_place(page: str) -> None:
    st.session_state["_wb_reset_pending_page"] = page
    st.session_state["active_app"] = page


def _reset_all_and_home() -> None:
    reset_all_work()
    st.session_state["active_app"] = "home"


def render_workbench(page: str, allowed: list[str], navigate) -> None:
    with st.container(key="hw_task_toolbar", horizontal=True, horizontal_alignment="right"):
        app = APP_BY_ID[page]
        section = app.home_slot[0] if app.home_slot else page
        area = {"consult":"고객 상담", "compare":"보험 비교 · 계산",
                "performance":"실적 관리", "resources":"자료 · 교육",
                "briefing":"브리핑", "sales_activity":"영업활동 관리"}.get(section, "업무 도구")
        st.markdown(
            '<div class="ws-trail"><span>화랑 WORKSPACE</span><b aria-hidden="true">/</b>'
            + area + '</div>', unsafe_allow_html=True,
        )
        st.button(
            "홈", icon=":material/home:", key="wb_home", type="tertiary",
            on_click=lambda: navigate("home", state=st.session_state),
        )
        with st.popover("도구 메뉴", icon=":material/more_horiz:"):
            choices = [app_id for app_id in allowed if app_id != page]
            def jump_to_selected():
                target = st.session_state.get("wb_jump")
                if target:
                    navigate(target, state=st.session_state)
            st.selectbox("다른 도구로 이동", choices, index=None,
                format_func=lambda app_id: APP_BY_ID[app_id].label,
                placeholder="도구 선택", key="wb_jump", on_change=jump_to_selected)
            if st.button("이 도구만 초기화", key="wb_reset"):
                reset_page_dialog(page)
            from modules.shared.legacy_workflow import render_workflow
            render_workflow(page, allowed=allowed)
            with st.expander("전체 작업 관리"):
                st.caption("현재 도구 외의 입력도 함께 초기화합니다.")
                if st.button("전체 작업 초기화", key="wb_reset_all"):
                    reset_all_dialog()


def dataset_overview(raw, candidates, excluded, review, label):
    """Show reconciliation without changing any business calculation filter."""
    st.subheader("업로드 자료 확인")
    for column, title, value in zip(
        st.columns(4),
        ("원본 계약", "검토 후보", "기준상 제외", "후보 중 확인 필요"),
        (len(raw), len(candidates), len(excluded), len(review)),
    ):
        column.metric(title, f"{value:,}건")
    st.caption("원본 = 검토 후보 + 기준상 제외. 확인 필요 건은 검토 후보에 포함되며, 수정 후 최종 집계가 달라질 수 있습니다.")
    if len(raw) != len(candidates) + len(excluded):
        st.warning("원본과 분류 건수가 일치하지 않습니다. 아래 내역을 확인하세요.")
    with st.expander("입력 자료 열·일부 행 확인"):
        st.write(" · ".join(str(column) for column in raw.columns if not str(column).startswith("_")))
        st.dataframe(raw.head(10), hide_index=True, use_container_width=True)
