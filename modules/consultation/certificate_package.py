"""Standalone certificate insert package, reusing the authorized KB parser and renderer."""
import streamlit as st
from modules.shared.local_time import today_kst
from modules.shared.runtime_cache import cached, digest_bytes, clear_scope
from modules.shared.upload_ui import guarded_upload
from modules.shared.error_reporting import record_error
from modules.consultation.analyzer_pdf_password import prepare_pdf_input
from modules.consultation.analyzer_pdf import extract_kb_pdf, convert_kb
from modules.consultation.customer_portfolio_ui import render_standalone_controls, _clear_prefix

def run():
    st.title("증권 전달 속지 패키지 제작")
    st.caption("나의 보험관리 포트폴리오 · 겉표지와 속지, 측면 라벨을 같은 디자인으로 제작합니다.")
    mode=st.radio("제작 방식",["KB 보장분석 PDF","공통 속지만 제작"],horizontal=True,key="cert_mode")
    if mode=="공통 속지만 제작":
        clear_scope("parse:certificate_package:")
        prepare_pdf_input(b"",prefix="cert_kb")
        name=st.text_input("고객명 (선택)",key="cert_common_name",max_chars=40,placeholder="빈칸으로 출력 가능")
        st.info("공통 안내·기록 속지 6종을 제작합니다. 계약 및 보장 금액은 표시하지 않습니다.")
        render_standalone_controls({"customer_name":name,"common_only":True},"common",common=True)
        return
    upload=guarded_upload("KB 보장분석 PDF 첨부",type=["pdf"],key="cert_pdf_upload",allow_encrypted_pdf=True)
    if upload is None:
        clear_scope("parse:certificate_package:")
        prepare_pdf_input(b"",prefix="cert_kb")
        _clear_prefix("cert_portfolio_")
        st.info("보장분석 PDF를 첨부하면 가입현황 및 핵심 보장을 포함한 8종의 속지를 선택할 수 있습니다.")
        return
    data=upload.getvalue()
    digest=digest_bytes(data)
    # Previous customer's controls/artifact must not remain visible on a new upload.
    if st.session_state.get("cert_input_digest")!=digest:
        _clear_prefix("cert_portfolio_")
        st.session_state["cert_input_digest"]=digest
    state=prepare_pdf_input(data,prefix="cert_kb")
    if not state.get("ready"):return
    try:
        raw=state.get("raw")
        if raw is None:
            raw=cached("parse:certificate_package:kb","kb-report-v4:"+digest,lambda:extract_kb_pdf(data))
        month=max(today_kst().strftime("%Y-%m"),raw["source_date"][:7])
        parsed=convert_kb(raw,month)
    except Exception as exc:
        _clear_prefix("cert_portfolio_")
        st.error(f"KB 보장분석 자료를 처리할 수 없습니다. 오류 번호 {record_error(exc,'certificate_package')}")
        return
    st.success(f"보장분석 완료 · 계약 {len(parsed.get('contracts',[]))}건")
    st.caption("조회일 "+str(parsed.get("source_date",""))+" · 납입 추정 기준월 "+month)
    from modules.consultation.analyzer_pdf_ui import review_medical_limits
    from modules.shared.runtime_cache import fingerprint
    parsed = review_medical_limits(parsed, digest+month, "cert_kb_")
    signature = fingerprint("medical_v1", digest, month, parsed["coverages"])
    render_standalone_controls(parsed, signature, upload_id=digest)
