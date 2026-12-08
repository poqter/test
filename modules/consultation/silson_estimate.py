"""Silson estimate page inside the existing WORKSPACE session."""
import io
import pandas as pd
import pdfplumber
import streamlit as st
from .silson_documents import amounts, read_page, detail_rows
from .silson_rules import estimate, FIELDS, INSTITUTIONS, PLANS


def run():
    prefix = "silson_est_"
    title, action = st.columns([4, 1])
    title.title("실손 예상금 계산기")
    if action.button("새 상담", key=prefix + "reset"):
        for key in list(st.session_state):
            if key.startswith(prefix):
                if key != prefix + "reset":
                    del st.session_state[key]
        st.rerun()
    inputs = st.container()
    with inputs:
        receipt = st.file_uploader("영수증 첨부", type=["pdf", "png", "jpg", "jpeg"], key=prefix+"receipt", help="첨부하면 자동으로 읽습니다. 직접 입력도 가능합니다.")
        identity = getattr(receipt, "file_id", "manual")
        page_number = 1
        pdf = bool(receipt and receipt.name.lower().endswith(".pdf"))
        if pdf:
            try:
                with pdfplumber.open(io.BytesIO(receipt.getvalue())) as doc:
                    if len(doc.pages) > 1:
                        page_number = st.selectbox("계산할 영수증 페이지", range(1, len(doc.pages)+1))
            except Exception:
                st.warning("PDF를 읽을 수 없습니다. 금액을 직접 입력해 주세요.")
        scope = f"{prefix}{identity}_{page_number}_"
        current = st.radio("가입 세대", PLANS, index=3, horizontal=True, format_func=lambda plan: plan.split()[0], key=prefix+"current")
        results = st.container()
        settings = st.container()
        rotation = 0
        if receipt:
            with settings.expander("영수증 페이지 방향"):
                rotation = st.selectbox("스캔 방향 보정", [0, 90, 180, 270], format_func=lambda n: f"{n}°", key=scope+"rotate")
        if receipt and st.session_state.get(scope+"rotation_read") != rotation:
            st.session_state[scope+"rotation_read"] = rotation
            for field in FIELDS:
                st.session_state[scope+field] = None
            st.session_state[scope+"read"] = True
            try:
                native = read_page(receipt.getvalue(), pdf, page_number, rotation)
                import re
                visits = set(re.findall(r"(?<![가-힣])(입원|통원|외래)(?![가-힣])", native))
                visits = {"통원" if item == "외래" else item for item in visits}
                institutions = set(re.findall(r"(?:기관종별|의료기관\s*종류)\s*[:：]?\s*(상급종합병원|종합병원|병원|의원)", native))
                st.session_state[scope+"visit"] = next(iter(visits)) if len(visits)==1 else None
                st.session_state[scope+"hospital"] = next(iter(institutions)) if len(institutions)==1 else None
                recognized = amounts(native)
                if all(v is None for v in recognized.values()):
                    st.warning("금액 열을 확인하지 못했습니다. 원본을 보고 입력해 주세요.")
                for field, value in recognized.items():
                    st.session_state[scope + field] = value
            except Exception:
                st.warning("문서를 읽지 못했습니다. 원본을 확인해 주세요.")
        missing = receipt and any(st.session_state.get(scope+field) is None for field in (FIELDS[0], FIELDS[2], FIELDS[3]))
        editor = st.expander("인식값 확인·수정" if receipt else "영수증 없이 직접 입력", expanded=bool(missing))
        with editor:
            visit, institution = st.columns(2)
            kind = visit.selectbox("진료 구분", ["통원", "입원"], index=None if receipt else 0, placeholder="진료 구분 확인", key=scope+"visit")
            inpatient = kind == "입원"
            hospital = institution.selectbox("의료기관", INSTITUTIONS, index=None if receipt else 0, placeholder="의료기관 종류 확인", key=scope+"hospital")
            def amount(field):
                return st.number_input(field, min_value=0, value=None, step=1,
                    placeholder="확인 필요" if st.session_state.get(scope+"read") else "금액 입력", key=scope+field)
            covered, full, private = [amount(field) for field in (FIELDS[0], FIELDS[2], FIELDS[3])]
            if all(value is not None for value in (covered, full, private)):
                st.write(f"영수증 환자 부담 합계 **{covered + full + private:,}원**")
            fund = amount(FIELDS[1])
            st.caption("공단부담금은 5세대 급여 통원 계산에 사용하며 환자 부담 합계에서 제외합니다.")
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
        detail_panel = st.expander("진료비 세부산정내역서 첨부 (선택)")
        with detail_panel:
            details = st.file_uploader("세부산정내역서", type=["pdf", "png", "jpg", "jpeg"], key=scope+"details")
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
                unresolved = int((edited["분류"].fillna("확인 필요") == "확인 필요").sum())
                if unresolved:
                    st.info(f"확인할 항목 {unresolved}건")
                agreed = st.checkbox("같은 진료 건의 비급여 항목임을 확인했습니다", key=row_key+"match")
                if edited["금액"].isna().any() or edited["금액"].sum() != private or not agreed:
                    st.warning("영수증 비급여 합계와 진료 건을 확인해 주세요. 세부내역은 아직 반영하지 않았습니다.")
                else:
                    eligible = int(edited.loc[edited["분류"] == "예상액에 포함", "금액"].sum())
                    pending = int(edited.loc[edited["분류"].fillna("확인 필요") == "확인 필요", "금액"].sum())
        with st.expander("약제비"):
            st.caption("별도 약국 영수증이 있으면 약제비 공제 조건 확인이 필요합니다.")
            pharmacy = st.checkbox("별도 약국 결제 있음", key=scope+"pharmacy")
            pharmacy_patient = pharmacy_fund = 0
            if pharmacy:
                pharmacy_patient = st.number_input("같은 통원 처방의 급여 약제비 본인부담금", min_value=0, value=None, key=scope+"rxpatient")
                pharmacy_fund = st.number_input("약제비 공단부담금", min_value=0, value=None, key=scope+"rxfund")
        comparisons = st.multiselect("다른 세대와 비교 (선택)", [plan for plan in PLANS if plan != current], key=prefix+"compare")

    with results:
        st.subheader("예상 결과", anchor="silson-result")
        st.caption("대표 약관 기준 예상액이며 실제 지급액과 다를 수 있습니다")
        for field, value in zip((FIELDS[0], FIELDS[2], FIELDS[3], "급여 약제비 본인부담금"), (covered, full, private, pharmacy_patient)):
            if value is None:
                if receipt:
                    st.info(f"인식값 확인·수정에서 {field} 금액을 확인해 주세요.")
                else:
                    st.caption("영수증을 첨부하거나 아래에서 금액을 직접 입력해 주세요.")
                return
        st.caption("전액본인부담금과 비급여는 보장 여부 확인 전 기본 예상액에서 제외합니다.")
        for plan in [current, *comparisons]:
            st.markdown(f"**{plan} · {'가입 유형' if plan == current else '비교 유형'}**")
            if pharmacy and (inpatient or plan in PLANS[:3]):
                st.info("이 유형의 별도 약제비 공제 조건은 확인이 필요합니다.")
                continue
            if kind is None or (hospital is None and not inpatient and plan != PLANS[0]):
                st.info("영수증에서 확인되지 않은 진료 구분 또는 의료기관 종류를 선택해 주세요.")
                continue
            bill = covered + pharmacy_patient
            insurer = fund + pharmacy_fund if fund is not None and pharmacy_fund is not None else None
            with st.expander("계약 한도·공제 조건"):
                cap = st.number_input("확인된 잔여 지급 한도 (원)", min_value=0, value=None, step=10000, key=scope+plan+"cap")
                deduction = st.number_input("통원 공제액 (원)", min_value=0, value=None, step=1000, key=scope+plan+"ded") if plan == PLANS[0] else 0
            if cap is None:
                cap = bill + eligible + pending
                st.caption("계약 잔여 한도 적용 전 예상액입니다. 한도를 입력하면 반영됩니다.")
            payout = None if deduction is None else estimate(plan, inpatient, hospital, bill, insurer, eligible, cap, deduction)
            if payout is None:
                st.info("계약 조건 또는 필요 금액 확인 후 계산할 수 있습니다.")
                continue
            st.metric("예상 보험금", f"{payout:,}원")
            st.write(f"예상 최종 환자 부담액  {bill + full + private - payout:,}원")
            if pending:
                st.caption(f"확인 중인 {pending:,}원을 제외한 예상액입니다.")
                with st.expander("이 항목이 인정되면?"):
                    alternative = estimate(plan, inpatient, hospital, bill, insurer, eligible+pending, cap, deduction)
                    st.write(f"예상 보험금 {alternative:,}원 · {alternative-payout:,}원 증가")
                    st.write(f"예상 최종 환자 부담액 {bill + full + private - alternative:,}원 · {alternative-payout:,}원 감소")
        with st.expander("적용 가정과 근거"):
            st.write("1세대는 입력한 통원 정액공제형, 2세대는 의료기관별 정액공제형, 3세대는 선택형Ⅱ 기준입니다. 계약의 공제와 한도가 일치하는 경우에 비교하세요.")
            st.write("4·5세대 급여 통원은 병·의원 1만 원, 종합·상급종합병원 2만 원 및 20% 중 큰 공제를 적용합니다. 5세대는 건강보험 본인부담률도 비교합니다. 비급여는 일반 비급여 또는 비중증 특약을 가정합니다.")
            st.link_button("금융위원회 4·5세대 비교 기준", "https://www.fsc.go.kr/no010101/86831")
