
# Stable facade: UI only; engines/parsers/exports are independently testable.
from modules.consultation.analyzer_model import (
    APP_VERSION,
    DEFAULT_COVERAGES,
    DISPLAY_NAMES,
    GROUP_RULES,
    COLORS,
    LOGO_BASE64,
    THIN_SIDE,
    MEDIUM_SIDE,
    THICK_SIDE,
    THIN_BORDER,
    _normalize_label,
    _to_number,
    _is_fully_paid,
    _format_won_text,
    _group_for,
    _extract_customer_name,
    _extract_age,
    parse_source_file,
)

from modules.consultation.analyzer_exports import (
    _set_outline,
    _set_vertical_borders,
    _extract_logo,
    _configure_print,
    _contract_column_width,
    _populate_analysis_sheet,
    _populate_proposal_sheet,
    build_analysis_file,
    build_analysis_from_data,
)

import hashlib
import base64
import re
from copy import copy
from datetime import datetime
from io import BytesIO

import openpyxl
import streamlit as st
from modules.shared.upload_ui import guarded_upload
from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from modules.shared.ui_components import page_footer, page_header, tool_guide


def _render_unclassified_details(parsed):
    """Read-only KB detail view; no changes to parsed data or report signatures."""
    rows = [row for row in parsed.get("details", []) if not row["targets"] and not row.get("summary_excluded")]
    if not rows:
        return
    from html import escape

    contracts = parsed["contracts"]
    def safe(value):
        return escape(str(value), quote=True)

    cells = []
    for row in rows:
        contract = contracts[row["contract"]]
        value = row.get("value")
        amount = ("미제공" if row.get("brief_amount_missing") else
                  "확인 필요" if value is None else
                  f"{value * 10000:,.2f}".rstrip("0").rstrip(".") + "원")
        fields = (
            ("보험회사", contract["company"]), ("상품명", contract["product"]),
            ("특약명", row["raw"]), ("가입금액", amount),
            ("원본 페이지", f'{row["page"]}p'), ("미분류 사유", row["reason"]),
        )
        cells.append("<tr>" + "".join(
            f'<td><span class="kb-detail-label">{safe(label)}</span>{safe(text)}</td>'
            for label, text in fields
        ) + "</tr>")
    headers = "".join(f"<th scope='col'>{label}</th>" for label in
                      ("보험회사", "상품명", "특약명", "가입금액", "원본 페이지", "미분류 사유"))
    # Native HTML disclosure does not trigger a Streamlit widget rerun.
    st.markdown("""
<style>
.kb-unclassified {border:1px solid #cbd5e1;border-radius:10px;padding:12px;margin:8px 0;}
.kb-unclassified summary {cursor:pointer;font-weight:600;}
.kb-unclassified table {width:100%;table-layout:fixed;border-collapse:collapse;margin-top:12px;}
.kb-unclassified th,.kb-unclassified td {padding:8px;vertical-align:top;overflow-wrap:anywhere;border-bottom:1px solid #cbd5e1;font-size:0.85rem;}
.kb-unclassified .kb-detail-label {display:none;}
@media (max-width: 767px) {
.kb-unclassified table,.kb-unclassified tbody,.kb-unclassified tr,.kb-unclassified td {display:block;width:100%;box-sizing:border-box;}
.kb-unclassified thead {display:none;}
.kb-unclassified tbody tr {border:1px solid #cbd5e1;border-radius:8px;margin:8px 0;padding:8px;}
.kb-unclassified td {border:0;padding:4px;}
.kb-unclassified .kb-detail-label {display:block;font-size:0.75rem;opacity:0.75;}
}
</style>
""" + f'<details class="kb-unclassified"><summary>미분류 담보 {len(rows)}건 · 상세 확인</summary>'
        + '<p>기존 보장분석 금액에 합산되지 않은 담보입니다. 가입금액은 원본 기준입니다.</p>'
        + f'<table><thead><tr>{headers}</tr></thead><tbody>{"".join(cells)}</tbody></table></details>',
        unsafe_allow_html=True)


def make_input_signature(main_bytes: bytes, mode: str, selected_labels: list[str]) -> str:
    digest = hashlib.sha256()
    digest.update(main_bytes)
    digest.update(mode.encode("utf-8"))
    digest.update("|".join(selected_labels).encode("utf-8"))
    return digest.hexdigest()


def _render_personal_selector(
    available_labels: list[str],
    default_labels: list[str],
    file_key: str,
    limits: dict,
) -> list[str]:
    """모든 보장항목을 구분별 카드에 펼쳐 보여주는 개인모드 선택기입니다."""
    prefix = f"analyzer_v2_cov_{file_key}_"
    default_set = set(default_labels)

    for label in available_labels:
        state_key = f"{prefix}{label}"
        if state_key not in st.session_state:
            st.session_state[state_key] = label in default_set

    col_all, col_default, col_clear = st.columns(3)
    if col_all.button("전체 선택", use_container_width=True, key=f"{prefix}all"):
        for label in available_labels:
            st.session_state[f"{prefix}{label}"] = True
    if col_default.button("기본 보장 선택", use_container_width=True, key=f"{prefix}default"):
        for label in available_labels:
            st.session_state[f"{prefix}{label}"] = label in default_set
    if col_clear.button("전체 해제", use_container_width=True, key=f"{prefix}clear"):
        for label in available_labels:
            st.session_state[f"{prefix}{label}"] = False

    grouped: dict[str, list[str]] = {}
    for label in available_labels:
        group = _group_for(label).replace("\n", " ")
        grouped.setdefault(group, []).append(label)

    card_columns = st.columns(3)
    for group_index, (group, labels) in enumerate(grouped.items()):
        selected_count = sum(bool(st.session_state[f"{prefix}{label}"]) for label in labels)
        with card_columns[group_index % 3]:
            with st.container(border=True):
                st.markdown(f"**{group}** · {selected_count}/{len(labels)}")
                for label in labels:
                    left, right = st.columns([3, 2])
                    left.checkbox(DISPLAY_NAMES.get(label, label), key=f"{prefix}{label}")
                    if label != "일반사망":
                        limits[label] = right.number_input(
                            f"{DISPLAY_NAMES.get(label,label)} 기준금액 (만원)",
                            min_value=0.0001, value=float(limits[label]) if limits.get(label) is not None else None, step=1.0,
                            format="%.4f", key=f"{prefix}limit_{label}", placeholder="미설정",
                        )

    selected = [label for label in available_labels if st.session_state[f"{prefix}{label}"]]
    st.caption(f"전체 {len(available_labels)}개 중 {len(selected)}개 선택")
    return selected


def _inject_analyzer_page_styles() -> None:
    """Local presentation only; does not alter parsing or workbook output."""
    st.markdown("""
    <style>
    .st-key-analyzer_page_inputs, .st-key-analyzer_page_results {
        background: #fff; border: 1px solid #dfe6ef; border-radius: 16px;
        padding: 24px; margin-bottom: 20px; box-shadow: 0 3px 12px #21344b04;
    }
    .st-key-analyzer_page_inputs h3, .st-key-analyzer_page_results h3 {
        font-size: 1.16rem !important; letter-spacing: -.025em;
        margin-bottom: 16px;
    }
    .st-key-analyzer_page_inputs [data-testid="stFileUploader"] {
        background: #f5f8fd; border: 1px dashed #aebfd5;
        border-radius: 12px; padding: 12px;
    }
    .st-key-analyzer_page_inputs [role="radiogroup"] {gap: 12px; flex-wrap: wrap;}
    .st-key-analyzer_page_inputs [role="radiogroup"] label {
        border: 1px solid #d4deec; border-radius: 10px; padding: 12px 18px;
        background: #fff; transition: background .18s, border-color .18s;
    }
    .st-key-analyzer_page_inputs [role="radiogroup"] label:has(input:checked) {
        background: #eff5ff; border-color: #3673cc;
    }
    .st-key-analyzer_page_results [data-testid="stMetric"] {padding: 12px 0;}
    .st-key-kb_cover_options {
        border-top: 1px solid #e1e7ef; padding-top: 14px; margin-top: 4px;
    }
    .st-key-kb_cover_options :is([data-testid="stTextInputRootElement"],
        [data-testid="stSelectbox"] [role="group"], [data-testid="stDateInputField"]) {
        border: 1px solid #bbcadb !important; border-radius: 9px !important;
    }
    .st-key-kb_cover_options :is([data-testid="stTextInputRootElement"], [role="group"]):focus-within {
        border-color: #3673cc !important;
    }
    .kb-cover-preview {
        font-size: .9rem; line-height: 1.6; padding: 10px 14px;
        color: #58697a; background: #f9f6ef; border-radius: 8px;
        border-left: 3px solid #b89555; overflow-wrap: anywhere;
    }
    .kb-cover-preview strong { color: #17233c; }
    .st-key-analyzer_page_inputs button:hover,
    .st-key-analyzer_page_results button:hover {transform: none !important;}
    @media(max-width: 760px) {
        .st-key-analyzer_page_inputs, .st-key-analyzer_page_results {padding: 16px;}
        .st-key-analyzer_page_inputs [data-testid="stHorizontalBlock"] {flex-wrap: wrap;}
        .st-key-analyzer_page_inputs [data-testid="stColumn"] {
            width: 100% !important; flex: 1 1 100% !important; min-width: 0 !important;
        }
    }
    @media(prefers-reduced-motion: reduce) {
        .st-key-analyzer_page_inputs *, .st-key-analyzer_page_results * {transition: none !important;}
    }
    </style>
    """, unsafe_allow_html=True)


def _restore_cover(name, position):
    st.session_state.update(kb_cover_name=name, kb_cover_position=position, kb_cover_show=True)


def _cover_options():
    """Keep a temporary display identity for this upload only."""
    from modules.shared.local_time import now_kst
    from modules.shared.self_affiliation import SIGNUP_POSITIONS

    profile = st.session_state.get("login_profile") or {}
    name = str(profile.get("display_name") or "").strip()
    position = str(profile.get("position_name") or SIGNUP_POSITIONS.get(profile.get("position_code"), "")).strip()
    owner = (profile.get("id"), name, position, st.session_state.get("analyzer_active_upload"))
    if st.session_state.get("kb_cover_owner") != owner:
        st.session_state["kb_cover_owner"] = owner
        _restore_cover(name, position)

    month_column, name_column, position_column = st.columns(3, vertical_alignment="bottom")
    controls, restore = st.columns([3, 1], vertical_alignment="center")
    show = controls.toggle("표지에 담당자 표시", key="kb_cover_show")
    restore.button("기본값 복원", key="kb_cover_restore", on_click=_restore_cover,
                   args=(name, position), use_container_width=True)
    chosen = month_column.date_input("납입 추정 기준월", value=now_kst().date().replace(day=1),
                                     key="kb_calc_month", help="선택한 날짜의 월을 사용합니다.")
    entered = name_column.text_input("담당자 이름", key="kb_cover_name", max_chars=30,
                                     disabled=not show, placeholder=name or "이름 입력")
    choices = list(dict.fromkeys([*SIGNUP_POSITIONS.values(), position, ""]))
    selected = position_column.selectbox("표지 표시 직책", choices, key="kb_cover_position",
                                         disabled=not show, filter_mode=None, format_func=lambda v: v or "직책 표시 안 함")
    staff_name = (" ".join(entered.split()) or name) if show else ""
    staff_position = selected if staff_name else ""
    label = f"담당자   {staff_name} {staff_position}".rstrip() if staff_name else "담당자 표시 안 함"
    from html import escape
    st.html('<div class="kb-cover-preview">표지 미리보기　<strong>' + escape(label) + '</strong></div>')
    return chosen.strftime("%Y-%m"), {"display_name": staff_name, "position_name": staff_position}


def run() -> None:
    page_header(
        "고객 상담",
        "보장 분석 도우미",
        "전체 보장분석 원본을 고객 상담용 엑셀로 자동 정리합니다.",
        "▤",
    )

    _inject_analyzer_page_styles()
    with st.container(key="analyzer_page_inputs"):
        st.markdown("### 01 · 자료와 분석 설정")
        upload_column, mode_column = st.columns([1.05, 1], gap="large")
        with upload_column:
            st.markdown("**전체 보장분석 원본**")
            with st.expander('예시 파일 · 업로드 안내'):
                from modules.consultation.analyzer_sample import sample_workbook
                st.download_button('익명 예시 XLSX 내려받기', sample_workbook(), on_click="ignore", file_name='HWARANG_analyzer_sample.xlsx', mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
                st.caption('XLSX는 계약사항 / 상품별보장내용 시트를 사용합니다. KB 전체 보장분석 PDF도 바로 업로드할 수 있습니다.')
            uploaded_main = guarded_upload(
                "전체 보장내용이 포함된 컨설팅보장분석.xlsx 또는 KB 보장분석 PDF를 업로드하세요",
                type=["xlsx", "pdf"],
                key="analyzer_v2_main_file",
                allow_encrypted_pdf=True,
            )

        parsed = None
        parse_error = None
        demo = False
        with upload_column:
            if uploaded_main is None:
                demo = st.toggle("가상 예시로 연습하기", key="analyzer_practice")
            else:
                st.session_state.pop("analyzer_practice", None)
            if demo:
                st.info("연습 중 · 가상 계약 2건입니다. 원본을 올리면 예시를 지우고 새로 분석합니다.")
        main_bytes = uploaded_main.getvalue() if uploaded_main is not None else (sample_workbook() if demo else b"")
        from modules.consultation.analyzer_state import reset_for_upload, sort_contracts, result_is_current
        upload_digest = reset_for_upload(st.session_state, main_bytes)
        is_pdf = bool(uploaded_main and uploaded_main.name.lower().endswith('.pdf'))
        from modules.consultation.analyzer_pdf_password import prepare_pdf_input
        pdf_state = prepare_pdf_input(main_bytes if is_pdf else b'')
        calculation_month = cover_profile = None
        if is_pdf:
            from modules.consultation.analyzer_pdf import parse_kb_pdf
            with st.container(key="kb_cover_options"):
                calculation_month, cover_profile = _cover_options()
        if main_bytes and (not is_pdf or pdf_state["ready"]):
            try:
                from contextlib import nullcontext
                parse_token = upload_digest + str(calculation_month) + ('_medical_v1' if is_pdf else '')
                cached_parse = st.session_state.get('analyzer_last_parse_token') == parse_token
                previous = st.session_state.get('kb_converted')
                if is_pdf and previous is not None and previous[0] == parse_token:
                    parsed = previous[1]
                else:
                    with (nullcontext() if cached_parse else st.spinner('원본 자료를 읽고 있습니다...')):
                        if is_pdf and pdf_state.get('raw') is not None:
                            from modules.consultation.analyzer_pdf import convert_kb
                            parsed = convert_kb(pdf_state['raw'], calculation_month)
                        else:
                            parsed = parse_kb_pdf(main_bytes, calculation_month) if is_pdf else parse_source_file(main_bytes)
                    if is_pdf:
                        st.session_state['kb_converted'] = (parse_token, parsed)
                st.session_state['analyzer_last_parse_token'] = parse_token
            except Exception as exc:
                parse_error = exc
                from modules.shared.error_reporting import record_error, user_message
                if is_pdf and isinstance(exc, ValueError):
                    st.error(str(exc))
                    st.info('기존 컨설팅보장분석.xlsx 파일은 계속 사용할 수 있습니다.')
                else:
                    profile = st.session_state.get("login_profile") or {}
                    diagnostics = [] if is_pdf and profile.get("role") == "super_admin" else None
                    reference = record_error(exc, "analyzer.parse", diagnostics=diagnostics)
                    st.error(user_message(reference))
                    if diagnostics:
                        with st.expander("최고관리자용 오류 진단"):
                            st.code(diagnostics[0], language="text")

        with mode_column:
            st.markdown("**분석 방식**")
            mode = st.radio(
                "분석 방식을 선택하세요",
                ["간편모드", "개인모드"],
                horizontal=True,
                key="analyzer_v2_mode",
                format_func=lambda value: {"간편모드":"자동 정리", "개인모드":"항목 직접 선택"}[value],
            )

            st.caption("자동 정리는 파일을 올리면 결과를 만듭니다. 항목 직접 선택은 출력할 보장을 고른 뒤 실행합니다.")

        result_area = st.container(key="analyzer_page_results")
        selected_labels: list[str] = []
        if parsed:
            if is_pdf:
                from modules.consultation.analyzer_pdf_ui import review_medical_limits
                parsed = review_medical_limits(parsed, parse_token, 'kb_')
            else:
                parsed = sort_contracts(parsed)
            available_labels = [item["label"] for item in parsed["coverages"]]
            from modules.consultation.analyzer_preferences import default_preferences, preferences, save_preferences
            saved, owner = (default_preferences(), "") if demo else preferences()
            defaults = saved["selected"]
            limits = dict(saved["limits"])
            default_labels = [label for label in available_labels if label in defaults]

            if mode == "간편모드":
                selected_labels = default_labels
                st.info(f"기본 보장 {len(selected_labels)}개가 자동으로 적용됩니다.")
            else:
                st.markdown("#### 출력할 보장항목")
                st.caption("구분별 카드에서 필요한 보장항목을 바로 체크하거나 해제하세요.")
                selected_labels = _render_personal_selector(
                    available_labels,
                    default_labels,
                    owner + upload_digest[:10],
                    limits,
                )
                if st.button("내 자동정리 기준으로 저장", disabled=demo or not selected_labels or not owner):
                    combined = [label for label in defaults if label not in available_labels] + selected_labels
                    save_preferences(owner, combined, limits)
            parsed = dict(parsed, comparison_limits=limits)
        elif not main_bytes:
            st.caption("원본 파일을 업로드하면 선택 가능한 전체 보장항목이 표시됩니다.")

        ready = bool(parsed) and bool(selected_labels) and parse_error is None
        signature = make_input_signature(main_bytes, mode, selected_labels) if ready else None

        if signature and is_pdf:
            from modules.shared.runtime_cache import fingerprint
            signature += fingerprint(parsed)
        should_generate = False
        if mode == "간편모드" and ready:
            current_result = st.session_state.get("analyzer_v2_result")
            should_generate = not result_is_current(current_result, signature)
        elif mode == "개인모드":
            st.markdown("**선택한 항목으로 분석**")
            should_generate = st.button(
                "보장 분석 시작",
                type="primary",
                disabled=not ready,
                use_container_width=True,
                key="analyzer_v2_run",
            )

        previous_result = st.session_state.get("analyzer_v2_result")
        if (mode == "개인모드" and is_pdf and ready and previous_result
                and previous_result.get("mode") == mode
                and previous_result.get("signature") != signature):
            should_generate = True

    with result_area:
        st.markdown("### 02 · 분석 결과 및 다운로드")
        if should_generate:
            # A valid analysis is independent of any particular export succeeding.
            st.session_state["analyzer_v2_result"] = {
                "signature": signature,
                "customer_name": parsed["customer_name"],
                "mode": mode,
                "coverage_count": len(selected_labels),
            }

        result = st.session_state.get("analyzer_v2_result")
        if result_is_current(result, signature):
            col1, col2, col3 = st.columns(3)
            col1.metric("고객명", result["customer_name"])
            col2.metric("분석 모드", result["mode"])
            col3.metric("보장항목", f"{result['coverage_count']}개")
            if is_pdf:
                _render_unclassified_details(parsed)
            from modules.consultation.coverage_downloads import render_reports
            render_reports(parsed, signature, selected_labels, result, cover_profile)
            from modules.consultation.customer_portfolio_ui import render_portfolio
            render_portfolio(parsed, signature, cover_profile)

        else:
            st.info("원본 파일을 업로드하면 결과를 확인할 수 있습니다." if not main_bytes else "출력할 보장항목을 확인하고 보장 분석을 시작하세요.")

    tool_guide(
        "사용 방법 및 출력 기준",
        "전체 보장분석 엑셀을 고객 상담용 보장표로 자동 정리합니다.",
        [
            ("원본 업로드", "컨설팅보장분석.xlsx 또는 KB 전체 보장분석 PDF를 등록합니다. PDF는 바로 출력할 수 있으며, 결과 엑셀에서 수정할 수 있습니다."),
            ("분석 방식 선택", "간편모드는 기본 보장을 적용하고, 개인모드는 출력 항목을 직접 선택합니다."),
            ("결과 확인", "생성된 상담용 보장표를 확인하고 엑셀로 내려받습니다."),
        ],
        criteria="- A3 세로형, 너비와 높이 각 1페이지 맞춤으로 생성됩니다.\n- 페이지 하단에 현재 페이지와 전체 페이지 번호가 표시됩니다.",
        caution="필요한 경우 엑셀 인쇄 화면에서 방향·배율·페이지 나누기를 조정할 수 있습니다.",
    )


    page_footer("보장 분석 도우미", APP_VERSION)


if __name__ == "__main__":
    run()
