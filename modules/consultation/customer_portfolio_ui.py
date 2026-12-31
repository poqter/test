"""Session-scoped shared portfolio controls for both authorized entrypoints."""
import re
import streamlit as st
from modules.consultation.customer_portfolio import SECTION_KEYS, SECTIONS, build_portfolio_pdf
from modules.shared.local_time import now_kst
from modules.shared.runtime_cache import fingerprint
from modules.shared.error_reporting import record_error

def _set_pages(prefix, allowed, enabled):
    for key in allowed:
        st.session_state[prefix+"page_"+key]=enabled

def _clear_prefix(prefix):
    for key in list(st.session_state):
        if isinstance(key,str) and key.startswith(prefix):
            st.session_state.pop(key,None)

def _controls(parsed, signature, staff, owner, prefix, *, common=False):
    allowed=tuple(k for k in SECTION_KEYS if not common or k not in ("contracts","coverage"))
    if st.session_state.get(prefix+"owner")!=owner:
        _clear_prefix(prefix)
        st.session_state[prefix+"owner"]=owner
        def restore_initial():
            for k,v in (("name","display_name"),("title","position_name"),("org","organization"),("phone","phone")):
                st.session_state[prefix+k]=str(staff.get(v) or "")
        restore_initial()
        _set_pages(prefix,allowed,True)
    st.caption("흰색 A4 · 8종 통합 디자인. 담당자 수정은 출력본에만 반영됩니다.")
    a,b,c=st.columns([2,2,1])
    name=a.text_input("포트폴리오 담당자 이름",key=prefix+"name",max_chars=30)
    title=b.text_input("포트폴리오 직책",key=prefix+"title",max_chars=30,placeholder="FP / 팀장 / 부지점장 등")
    def restore():
        for k,v in (("name","display_name"),("title","position_name"),("org","organization"),("phone","phone")):
            st.session_state[prefix+k]=str(staff.get(v) or "")
    c.button("기본값 복원",key=prefix+"restore",on_click=restore,use_container_width=True)
    x,y=st.columns(2)
    org=x.text_input("소속 (선택)",key=prefix+"org",max_chars=80)
    phone=y.text_input("연락처 (선택)",key=prefix+"phone",max_chars=40,placeholder="미입력 시 손글씨 기재란")
    st.radio("편지 작성 방식",["손글씨용 빈 편지지","자동 작성 편지"],horizontal=True,key=prefix+"letter_mode")
    handwritten=st.session_state[prefix+"letter_mode"]=="손글씨용 빈 편지지"
    l,r=st.columns(2)
    l.button("속지 전체 선택",key=prefix+"all",on_click=_set_pages,args=(prefix,allowed,True),use_container_width=True)
    r.button("속지 전체 해제",key=prefix+"none",on_click=_set_pages,args=(prefix,allowed,False),use_container_width=True)
    columns=st.columns(2)
    chosen=[]
    for i,(key,label) in enumerate(SECTIONS):
        if key not in allowed:continue
        if columns[i%2].checkbox(label,key=prefix+"page_"+key):chosen.append(key)
    st.caption(f"기본 속지 {len(chosen)} / {len(allowed)}장 선택 · 계약 또는 담보가 많으면 계속 페이지가 추가됩니다.")
    output_staff={"display_name":name.strip(),"position_name":title.strip(),"organization":org.strip(),"phone":phone.strip()}
    day=now_kst().date()
    token=fingerprint("premium8",signature,parsed.get("customer_name"),day,owner,output_staff,chosen,handwritten)
    if st.session_state.get(prefix+"artifact",{}).get("token")!=token:
        st.session_state.pop(prefix+"artifact",None)
    if st.button("선택한 속지 PDF 만들기",type="primary",disabled=not chosen,key=prefix+"generate",use_container_width=True):
        try:
            with st.spinner("고객 맞춤 포트폴리오 생성 중…"):
                data,pages=build_portfolio_pdf(parsed,output_staff,chosen,as_of=day,handwritten=handwritten)
            st.session_state[prefix+"artifact"]={"token":token,"data":data,"pages":pages}
        except Exception as exc:
            st.error(f"포트폴리오 생성에 실패했습니다. 오류 번호 {record_error(exc,'analyzer.portfolio')}")
    artifact=st.session_state.get(prefix+"artifact")
    if artifact and artifact["token"]==token:
        filename=re.sub(r'[\\/:*?"<>|]+',"_",str(parsed.get("customer_name") or "공통속지")).strip() or "고객"
        st.success(f"A4 PDF {artifact['pages']}쪽 생성 완료")
        st.download_button("고객 보험관리 포트폴리오 PDF 다운로드",data=artifact["data"],file_name=f"{filename}_보험관리_포트폴리오_{day:%Y%m%d}.pdf",
                           mime="application/pdf",on_click="ignore",use_container_width=True,key=prefix+"download")

@st.fragment
def render_portfolio(parsed, signature, cover_profile=None):
    profile=st.session_state.get("login_profile") or {}
    staff=profile if cover_profile is None else cover_profile
    owner=(st.session_state.get("analyzer_active_upload"),profile.get("id"))
    with st.expander("고객 보험관리 포트폴리오 (A4 PDF)",expanded=False):
        _controls(parsed,signature,staff,owner,"kb_portfolio_")

def render_standalone_controls(parsed, signature, *, common=False):
    profile=st.session_state.get("login_profile") or {}
    owner=(signature,profile.get("id"),common)
    _controls(parsed,signature,profile,owner,"cert_portfolio_",common=common)
