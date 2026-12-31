"""Upload-scoped UI; the existing analyzer and its exports remain unchanged."""
import re
import streamlit as st
from modules.consultation.customer_portfolio import SECTION_KEYS, SECTIONS, build_portfolio_pdf
from modules.shared.local_time import now_kst
from modules.shared.runtime_cache import fingerprint
from modules.shared.error_reporting import record_error

def _set_pages(enabled):
    for key in SECTION_KEYS:
        st.session_state["kb_portfolio_page_"+key]=enabled

@st.fragment
def render_portfolio(parsed, signature, cover_profile=None):
    profile=st.session_state.get("login_profile") or {}
    staff=profile if cover_profile is None else cover_profile
    owner=(st.session_state.get("analyzer_active_upload"),profile.get("id"))
    if st.session_state.get("kb_portfolio_owner")!=owner:
        for key in list(st.session_state):
            if key.startswith("kb_portfolio_"):st.session_state.pop(key,None)
        st.session_state["kb_portfolio_owner"]=owner
        st.session_state["kb_portfolio_name"]=staff.get("display_name") or ""
        st.session_state["kb_portfolio_title"]=staff.get("position_name") or ""
        _set_pages(True)
    with st.expander("고객 보험관리 포트폴리오 (A4 PDF)",expanded=False):
        st.caption("현재 보장분석 결과로 필요한 속지만 출력합니다. 담당자 수정은 출력본에만 반영됩니다.")
        a,b,c=st.columns([2,2,1])
        name=a.text_input("포트폴리오 담당자 이름",key="kb_portfolio_name",max_chars=30)
        title=b.text_input("포트폴리오 직책",key="kb_portfolio_title",max_chars=30,placeholder="FP / 팀장 / 부지점장 등")
        def restore():
            st.session_state["kb_portfolio_name"]=staff.get("display_name") or ""
            st.session_state["kb_portfolio_title"]=staff.get("position_name") or ""
        c.button("기본값 복원",key="kb_portfolio_restore",on_click=restore,use_container_width=True)
        x,y=st.columns(2)
        org=x.text_input("소속 (선택)",key="kb_portfolio_org",max_chars=80)
        phone=y.text_input("연락처 (선택)",key="kb_portfolio_phone",max_chars=60)
        l,r=st.columns(2)
        l.button("속지 전체 선택",key="kb_portfolio_all",on_click=_set_pages,args=(True,),use_container_width=True)
        r.button("속지 전체 해제",key="kb_portfolio_none",on_click=_set_pages,args=(False,),use_container_width=True)
        columns=st.columns(2)
        chosen=[]
        for i,(key,label) in enumerate(SECTIONS):
            if columns[i//8].checkbox(label,key="kb_portfolio_page_"+key):
                chosen.append(key)
        st.caption(f"기본 속지 {len(chosen)} / {len(SECTION_KEYS)}장 선택 · 계약 또는 담보가 많으면 계속 페이지가 추가됩니다.")
        # Reuse server/session owned analysis. Generate only when explicitly requested.
        output_staff={"display_name":name.strip(),"position_name":title.strip(),"organization":org.strip(),"phone":phone.strip()}
        day=now_kst().date()
        token=fingerprint(signature,day,owner,output_staff,chosen)
        if st.session_state.get("kb_portfolio_artifact",{}).get("token")!=token:
            st.session_state.pop("kb_portfolio_artifact",None)
        if st.button("선택한 속지 PDF 만들기",type="primary",disabled=not chosen,key="kb_portfolio_generate",use_container_width=True):
            try:
                with st.spinner("고객 맞춤 포트폴리오 생성 중…"):
                    data,pages=build_portfolio_pdf(parsed,output_staff,chosen,as_of=day)
                st.session_state["kb_portfolio_artifact"]={"token":token,"data":data,"pages":pages}
            except Exception as exc:
                st.error(f"포트폴리오 생성에 실패했습니다. 오류 번호 {record_error(exc,'analyzer.portfolio')}")
        artifact=st.session_state.get("kb_portfolio_artifact")
        if artifact and artifact["token"]==token:
            filename=re.sub(r'[\\/:*?"<>|]+',"_",str(parsed.get("customer_name") or "고객")).strip() or "고객"
            st.success(f"A4 PDF {artifact['pages']}쪽 생성 완료")
            st.download_button("고객 보험관리 포트폴리오 PDF 다운로드",data=artifact["data"],file_name=f"{filename}_보험관리_포트폴리오_{day:%Y%m%d}.pdf",
                               mime="application/pdf",on_click="ignore",use_container_width=True,key="kb_portfolio_download")
