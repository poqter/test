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
    st.caption("대표 약관 기준 예상액이며 실제 지급액과 다를 수 있습니다")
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
    rotation = st.selectbox("스캔 방향 보정", [0, 90, 180, 270], format_func=lambda n: f"{n}°", key=scope+"rotate") if receipt else 0
    if receipt and st.button("선택한 영수증 읽기"):
        try:
            native = read_page(receipt.getvalue(), pdf, page_number, rotation)
            recognized = amounts(native)
            if all(v is None for v in recognized.values()):
                st.warning("금액 열을 확인하지 못했습니다. 원본을 보고 입력해 주세요.")
            for field, value in recognized.items():
                st.session_state[scope + field] = value
        except Exception:
            st.warning("문서를 읽지 못했습니다. 원본을 확인해 주세요.")
    if receipt:
        with st.expander("원본 금액 보기"):
            try:
                if pdf:
                    with pdfplumber.open(io.BytesIO(receipt.getvalue())) as doc:
                        st.image(doc.pages[page_number-1].to_image(resolution=100).original)
                else:
                    st.image(receipt.getvalue())
            except Exception:
                st.info("원본 미리보기를 열 수 없습니다.")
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
        pharmacy_patient = pharmacy_fund = 0
        if pharmacy:
            pharmacy_patient = st.number_input("같은 통원 처방의 급여 약제비 본인부담금", min_value=0, value=None, key=scope+"rxpatient")
            pharmacy_fund = st.number_input("약제비 공단부담금", min_value=0, value=None, key=scope+"rxfund")
    selected = st.multiselect("가입 유형과 비교할 유형", PLANS, default=[PLANS[3]], key=scope+"plans")
    if any(x is None for x in (covered, full, private, pharmacy_patient)):
        st.info("환자 부담 금액과 약제비 조건 확인이 필요합니다.")
        return
    st.caption("전액본인부담금과 비급여는 보장 여부 확인 전 기본 예상액에서 제외합니다.")
    for plan in selected:
        st.subheader(plan)
        if pharmacy and (inpatient or plan in PLANS[:3]):
            st.info("이 유형의 별도 약제비 공제 조건은 확인이 필요합니다.")
            continue
        bill = covered + pharmacy_patient
        insurer = fund + pharmacy_fund if fund is not None and pharmacy_fund is not None else None
        cap = st.number_input("확인된 잔여 지급 한도 (원)", min_value=0, value=None, step=10000, key=scope+plan+"cap")
        deduction = st.number_input("통원 공제액 (원)", min_value=0, value=None, step=1000, key=scope+plan+"ded") if plan == PLANS[0] else 0
        payout = None if deduction is None else estimate(plan, inpatient, hospital, bill, insurer, eligible, cap, deduction)
        if payout is None:
            st.info("계약 조건 또는 필요 금액 확인 후 계산할 수 있습니다.")
            continue
        st.metric("현재 반영한 항목 기준 예상 보험금", f"{payout:,}원")
        st.write(f"이 조건에서 예상 환자 부담액  {bill + full + private - payout:,}원")
        if pending:
            with st.expander("확인 필요 항목이 인정될 경우"):
                alternative = estimate(plan, inpatient, hospital, bill, insurer, eligible+pending, cap, deduction)
                st.write(f"예상 보험금 {alternative:,}원 · 차이 {alternative-payout:,}원")
    with st.expander("적용 가정과 근거"):
        st.write("1세대는 입력한 통원 정액공제형, 2세대는 의료기관별 정액공제형, 3세대는 선택형Ⅱ 기준입니다. 계약의 공제와 한도가 일치하는 경우에 비교하세요.")
        st.write("4·5세대 급여 통원은 병·의원 1만 원, 종합·상급종합병원 2만 원 및 20% 중 큰 공제를 적용합니다. 5세대는 건강보험 본인부담률도 비교합니다. 비급여는 일반 비급여 또는 비중증 특약을 가정합니다.")
        st.link_button("금융위원회 4·5세대 비교 기준", "https://www.fsc.go.kr/no010101/86831")
