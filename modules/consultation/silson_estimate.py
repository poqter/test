"""Silson estimate page inside the existing WORKSPACE session."""
import io
import pandas as pd
import pdfplumber
import streamlit as st
from .silson_documents import amounts, read_page, detail_rows
from .silson_rules import estimate, FIELDS, INSTITUTIONS, PLANS


def run():
    st.title("실손 예상금 계산기")
    prefix = "silson_est_"
    if st.button("새 상담", key=prefix + "reset"):
        for key in list(st.session_state):
            if key.startswith(prefix) and key != prefix + "reset":
                del st.session_state[key]
        st.rerun()
    inpatient = st.radio("진료 구분", ["통원", "입원"], horizontal=True) == "입원"
    hospital = st.selectbox("의료기관", INSTITUTIONS)
    receipt = st.file_uploader("영수증 첨부", type=["pdf", "png", "jpg", "jpeg"], key=prefix+"receipt")
    identity = getattr(receipt, "file_id", "manual")
    page_number = 1
    pdf = bool(receipt and receipt.name.lower().endswith(".pdf"))
    if pdf:
        try:
            with pdfplumber.open(io.BytesIO(receipt.getvalue())) as doc:
                page_number = st.selectbox("계산할 영수증 페이지", range(1, len(doc.pages)+1))
        except Exception:
            st.warning("PDF를 읽을 수 없습니다. 금액을 직접 입력해 주세요.")
    scope = f"{prefix}{identity}_{page_number}_"
    if receipt and st.button("선택한 영수증 읽기"):
        try:
            native = read_page(receipt.getvalue(), pdf, page_number)
            for field, value in amounts(native).items():
                st.session_state[scope + field] = value
        except Exception:
            st.warning("문서를 읽지 못했습니다. 원본을 확인해 주세요.")
    vals = [st.number_input(field, min_value=0, value=None, step=1, placeholder="확인 필요", key=scope+field) for field in FIELDS]
    covered, fund, full, private = vals
    details = st.file_uploader("비급여 세부내역 대조 (선택)", type=["pdf", "png", "jpg", "jpeg"], key=scope+"details")
    eligible = pending = 0
    if details:
        detail_scope = scope + details.file_id
        detail_pdf = details.name.lower().endswith(".pdf")
        number = 1
        if detail_pdf:
            try:
                with pdfplumber.open(io.BytesIO(details.getvalue())) as doc:
                    number = st.selectbox("세부내역 페이지", range(1, len(doc.pages)+1), key=detail_scope+"page")
            except Exception:
                st.warning("세부내역 PDF 확인 필요")
                return
        row_key = detail_scope + str(number)
        if st.button("세부항목 읽기", key=row_key+"read"):
            try:
                st.session_state[row_key+"rows"] = detail_rows(read_page(details.getvalue(), detail_pdf, number))
            except Exception:
                st.warning("세부내역 확인 필요")
        rows = st.session_state.get(row_key+"rows", [])
        frame = pd.DataFrame(rows, columns=["항목명", "코드", "금액", "분류", "이유"])
        frame["금액"] = frame["금액"].astype("Int64")
        edited = st.data_editor(frame, num_rows="dynamic", key=row_key+"editor", hide_index=True,
            column_config={"금액": st.column_config.NumberColumn(min_value=0, step=1),
            "분류": st.column_config.SelectboxColumn(options=["예상액에 포함", "계산에서 제외", "확인 필요"])})
        if not edited.empty:
            agreed = st.checkbox("같은 진료 건의 비급여 항목임을 확인했습니다", key=row_key+"match")
            if edited["금액"].isna().any() or edited["금액"].sum() != private or not agreed:
                st.warning("영수증 비급여 합계와 진료 건을 확인해 주세요. 세부내역은 아직 반영하지 않았습니다.")
            else:
                eligible = int(edited.loc[edited["분류"] == "예상액에 포함", "금액"].sum())
                pending = int(edited.loc[edited["분류"] == "확인 필요", "금액"].sum())
    with st.expander("약제비"):
        st.caption("별도 약국 영수증이 있으면 약제비 공제 조건 확인이 필요합니다.")
        pharmacy = st.checkbox("별도 약국 결제 있음", key=scope+"pharmacy")
    selected = st.multiselect("가입 유형과 비교할 유형", PLANS, default=[PLANS[3]], key=scope+"plans")
    if any(x is None for x in (covered, full, private)) or pharmacy:
        st.info("환자 부담 금액과 약제비 조건 확인이 필요합니다.")
        return
    st.caption("전액본인부담금과 비급여는 보장 여부 확인 전 기본 예상액에서 제외합니다.")
    for plan in selected:
        st.subheader(plan)
        cap = st.number_input("확인된 잔여 지급 한도 (원)", min_value=0, value=None, step=10000, key=scope+plan+"cap")
        deduction = st.number_input("통원 공제액 (원)", min_value=0, value=None, step=1000, key=scope+plan+"ded") if plan == PLANS[0] else 0
        payout = None if deduction is None else estimate(plan, inpatient, hospital, covered, fund, eligible, cap, deduction)
        if payout is None:
            st.info("계약 조건 또는 필요 금액 확인 후 계산할 수 있습니다.")
            continue
        st.metric("현재 반영한 항목 기준 예상 보험금", f"{payout:,}원")
        st.write(f"이 조건에서 예상 환자 부담액  {covered + full + private - payout:,}원")
        if pending:
            with st.expander("확인 필요 항목이 인정될 경우"):
                alternative = estimate(plan, inpatient, hospital, covered, fund, eligible+pending, cap, deduction)
                st.write(f"예상 보험금 {alternative:,}원 · 차이 {alternative-payout:,}원")
    st.caption("대표 약관 기준 예상액이며 실제 지급액과 다를 수 있습니다")
