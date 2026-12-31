"""A4 customer portfolio; consume the existing analyzer data without reparsing.

No network, disk persistence, or additional runtime dependency. Only selected
sections are rendered; continuation pages and contents are numbered together.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from io import BytesIO
from math import isfinite
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

from modules.consultation.coverage_payments import monthly_summary, payment_status, ACTIVE, PAID, ESTIMATED, UNKNOWN
from modules.shared.local_time import today_kst
from modules.shared.report_fonts import coverage_fonts, customer_pdf_fonts, pdf_text
from reportlab.pdfbase import pdfmetrics

SECTIONS = (
    ("cover", "고객 전용 표지 및 목차"),
    ("letter", "고객님께 드리는 편지"),
    ("contracts", "보험 가입현황 및 납입 계획"),
    ("coverage", "나의 핵심 보장"),
    ("review", "보험관리 계획 및 점검"),
    ("claim_guide", "보험금 청구 가이드"),
    ("claim_record", "보험금 청구 및 수령 기록"),
    ("advisor", "나의 보험 담당자"),
)
SECTION_KEYS = tuple(k for k, _ in SECTIONS)
SECTION_NAMES = dict(SECTIONS)
DIAG = ("일반암", "유사암", "뇌혈관", "뇌졸중", "뇌출혈", "허혈성심장질환", "급성심근경색증")
DIAG_EXTRA = ("고액암","이차암(재진단,계속암)","중증치매","경증치매","암산정특례","뇌혈관산정특례","심장질환산정특례","중증치매산정특례")
LIFE_DEFAULT = ("질병수술", "상해수술", "질병종수술", "상해종수술", "질병입원", "상해입원",
                "질병입원(실손)", "질병통원(실손)", "상해입원(실손)", "상해통원(실손)",
                "질병사망", "재해(상해)사망")
NAVY, GOLD, INK, MUTED, LINE, LIGHT = map(HexColor, ("#142E49","#A8874B","#172A3A","#536676","#CDD6DE","#F2F5F8"))
W, H = A4
L, R = 62, W-45
WIDTH = R-L

def _s(value):
    return "" if value is None else str(value)

def _clean(value):
    return " ".join(pdf_text(_s(value)).split())

def _number(value):
    if isinstance(value, bool):
        return None
    try:
        n = float(_s(value).replace(",", "").strip())
        return n if isfinite(n) and n >= 0 else None
    except (ValueError, TypeError):
        return None

def _money(value):
    n = _number(value)
    return UNKNOWN if n is None else f"{n:,.6f}".rstrip("0").rstrip(".")

def _contract_name(row):
    return " / ".join(_clean(row.get(k)) for k in ("company","product") if row.get(k)) or UNKNOWN

def _premium(row):
    # A displayed zero may mean premium not supplied.
    if row.get("premium_missing") or _number(row.get("monthly")) is None:
        return UNKNOWN
    return _money(row["monthly"])

def _payment_year(row):
    import re
    if payment_status(row) not in (ACTIVE, ESTIMATED):
        return UNKNOWN
    match = re.fullmatch(r"월납\s*/\s*(\d{4})", _s(row.get("payment_cycle")).strip())
    return match[1] + "년 (추정)" if match else UNKNOWN

def _coverage_rows(parsed):
    """Preserve parser warnings; never turn a common/combined limit into a confirmed total."""
    missing = {target for record in parsed.get("details", []) if record.get("brief_amount_missing")
               for target in record.get("targets", [])}
    by_label = {}
    for item in parsed.get("coverages", []):
        key = item.get("label")
        v = list(item.get("values", []))
        numbers = [_number(x) for x in v]
        # Classified medical cells already carry the pending state. A verified
        # manual amount must survive even if its original detail was blank.
        unresolved = key in missing and not item.get('kb_medical_detail')
        pending = unresolved or len(v) != len(parsed.get("contracts", [])) or any(x is None for x in numbers)
        total = sum(x for x in numbers if x is not None)
        shown = UNKNOWN if pending else _money(total) if total else "원본상 0"
        if key in by_label:
            # Repeated category can be a parsing ambiguity, not two independent benefits.
            shown, pending = UNKNOWN, True
        by_label[key] = (item.get("display") or key, shown, pending or total > 0)
    def row(k):
        display, shown, _ = by_label.get(k, (k, UNKNOWN, False))
        return [display, shown, "약관 확인"]
    diagnoses = list(DIAG) + [k for k in DIAG_EXTRA if k not in DIAG and by_label.get(k, ("","",False))[2]]
    other = [k for k in LIFE_DEFAULT if k in by_label]
    other += [k for k,v in by_label.items() if k not in diagnoses and k not in other and v[2]]
    return [row(k) for k in diagnoses], [row(k) for k in other] or [["기타 보장", UNKNOWN, "원본 확인"]]

def build_portfolio_pdf(parsed, profile=None, selected_sections=None, *, as_of=None, design_note="", handwritten=True):
    """Approved 8-section white-stock design. Data is consumed read-only.
    Continuation pages are planned before rendering, so the cover index remains accurate.
    """
    profile=profile or {}
    keys=SECTION_KEYS if selected_sections is None else tuple(selected_sections)
    if not keys or set(keys)-set(SECTION_KEYS): raise ValueError("출력할 속지를 한 개 이상 선택해 주세요.")
    selected=set(keys)
    customer=_clean(parsed.get("customer_name"))
    customer_label=(customer+" 님") if customer else ""
    staff=" ".join(v for v in (_clean(profile.get("display_name")), _clean(profile.get("position_name"))) if v)
    phone=_clean(profile.get("phone"))
    as_of=str(as_of or today_kst())
    source_date=_clean(parsed.get("source_date")) or "원본 기준"
    basis=_clean(parsed.get("calculation_month")) or as_of[:7]
    contracts=list(parsed.get("contracts",[]))
    summary,counts=monthly_summary(contracts)
    diag,life=_coverage_rows(parsed)
    common=bool(parsed.get("common_only"))
    if common and selected.intersection({"contracts","coverage"}):
        raise ValueError("공통 속지 모드에서는 보장분석 자료가 필요한 속지를 선택할 수 없습니다.")
    stream=BytesIO()
    reg,bold=coverage_fonts()
    serif,_=customer_pdf_fonts()
    fonts={"Regular":reg,"Bold":bold,"Serif":serif}
    N='#183047'; G='#A4874E'; I='#263747'; M='#526373'; D='#D3D9DE'
    W,H=A4
    L,R=57,W-45; CW=R-L
    c=canvas.Canvas(stream,pagesize=A4,pageCompression=1)
    c.setTitle("나의 보험관리 포트폴리오")
    def col(x):return HexColor(x)
    def tx(s,x,y,size=11,f='Regular',color=I,align='left'):
        c.setFont(fonts[f],size);c.setFillColor(col(color))
        getattr(c,{'left':'drawString','right':'drawRightString','center':'drawCentredString'}[align])(x,H-y-size*.85,s)
    def p(s,x,y,w=CW,size=11,leading=17,f='Regular',color=I):
        a=Paragraph(escape(s),ParagraphStyle('p',fontName=fonts[f],fontSize=size,leading=leading,textColor=col(color),wordWrap='CJK'))
        _,h=a.wrap(w,1000);a.drawOn(c,x,H-y-h);return h
    def line(x,y,x2,color=D,th=.55):
        c.setStrokeColor(col(color));c.setLineWidth(th);c.line(x,H-y,x2,H-y)
    def vline(x,y,y2,color=D,th=.55):
        c.setStrokeColor(col(color));c.setLineWidth(th);c.line(x,H-y,x,H-y2)
    def rect(x,y,w,h,color=G,th=.7):
        c.setStrokeColor(col(color));c.setLineWidth(th);c.rect(x,H-y-h,w,h,fill=0,stroke=1)
    def section(title,y):
        line(L,y+6,L+16,G,1.7);tx(title,L+27,y-1,14,'Bold',N)
    def header(num,category,title,sub):
        tx('PERSONAL INSURANCE PORTFOLIO',L,31,8,'Bold',N)
        tx('CUSTOMER COPY',R,31,8,'Regular',M,'right')
        line(L,49,R,G,.8)
        tx(category,R,64,9,'Bold',G,'right')
        tx(title,L,80,27,'Bold',N)
        p(sub,L,119,size=11,color=M)
        line(L,793,R,D,.6)
        tx('나의 보험관리 포트폴리오',L,805,8,'Regular',M)
        tx(f'{num:02d} / {total:02d}',R,805,9,'Bold',N,'right')
    def footer_note(s,y=754):
        p(s,L,y,CW,8.8,13,'Regular',M)
    def end():c.showPage()
    def fields(label,value,x,y,w):
        tx(label,x,y,9,'Regular',M)
        value=_clean(value)
        sz=12
        while sz>8.5 and pdfmetrics.stringWidth(value,fonts['Bold'],sz)>w: sz-=.5
        if pdfmetrics.stringWidth(value,fonts['Bold'],sz)>w:
            style=ParagraphStyle('field',fontName=fonts['Bold'],fontSize=8.5,leading=11,wordWrap='CJK')
            original=value
            while Paragraph(escape(value),style).wrap(w,1000)[1]>22:
                original=original[:-1];value=original+'…'
            p(value,x,y+16,w,8.5,11,'Bold',N)
        else: tx(value,x,y+19,sz,'Bold',N)
        line(x,y+42,x+w)
    def metric(label,value,x,y,w,sub=''):
        tx(label,x,y,10,'Regular',M)
        sz=25
        while sz>11 and pdfmetrics.stringWidth(value,fonts['Bold'],sz)>w-5: sz-=1
        tx(value,x,y+21,sz,'Bold',N)
        if sub:tx(sub,x,y+54,9,'Regular',M)
    def checkbox(s,x,y,w):
        rect(x,y+1,9,9,M,.65);p(s,x+17,y-1,w-17,10.5,15)
    def ruled(y,n=3,gap=29,x=L,x2=R):
        for i in range(n):line(x,y+i*gap,x2,D,.5)
    def tbl(x,y,widths,headers,rows,heights=None,sz=10.2):
        h=30; xx=x
        for w,head in zip(widths,headers):
            p(head,xx+6,y+7,w-12,9.5,13,'Bold',N);xx+=w
        line(x,y+h,x+sum(widths),G,.8)
        yy=y+h
        for i,row in enumerate(rows):
            hh=heights[i] if heights else 43
            xx=x
            for j,(w,val) in enumerate(zip(widths,row)):
                ph=p(val,xx+6,yy+9,w-12,sz,14,'Bold' if j==0 else 'Regular')
                if ph>hh-12: raise ValueError('속지 표의 글자 높이가 초과되었습니다.')
                xx+=w
            line(x,yy+hh,x+sum(widths),D,.55);yy+=hh
        return yy
    def row_height(row,widths,min_h=43):
        heights=[]
        for j,(v,w) in enumerate(zip(row,widths)):
            style=ParagraphStyle("measure",fontName=fonts["Bold" if j==0 else "Regular"],fontSize=10.2,leading=14,wordWrap="CJK")
            heights.append(Paragraph(escape(v),style).wrap(w-12,1000)[1])
        return max(min_h,max(heights,default=0)+18)
    def chunk_rows(rows,widths,limit,min_h,continuation_limit=520):
        chunks=[]; part=[]; used=0
        for row in rows:
            row=[_clean(v) for v in row]
            # Bound abnormal long cells with explicit source-reference marker.
            while row_height(row,widths,min_h)>min(220,limit):
                j=max(range(len(row)),key=lambda i:len(row[i])/widths[i])
                row[j]=row[j][:max(1,int(len(row[j])*.7))]+" ... (원본 확인)"
            hh=row_height(row,widths,min_h)
            if part and used+hh>(limit if not chunks else continuation_limit):chunks.append(part);part=[];used=0
            part.append((row,hh));used+=hh
        if part or not chunks:chunks.append(part)
        return chunks
    cw=[196,79,89,CW-364]
    def premium(row):
        value=_premium(row)
        return value+"원" if _number(row.get("monthly")) is not None and value!=UNKNOWN else value
    contract_rows=[]
    for row in contracts:
        status=payment_status(row)
        period=row.get("coverage_period") or UNKNOWN
        pay="납입 완료" if status==PAID else "완납 추정" if status==ESTIMATED else _payment_year(row)
        contract_rows.append([_contract_name(row),premium(row),status+" / "+str(row.get("payment_count") or UNKNOWN),pay+" / "+period])
    cp=chunk_rows(contract_rows,cw,244,55)
    # The 3 main diagnosis benefits are prominent. Other covered, unconfirmed,
    # and core zero values are shown as a structured list, never as a claim payout.
    # Use canonical order for primary entries; the first seven entries always DIAG.
    primary=[diag[DIAG.index(k)] for k in ("일반암","뇌혈관","허혈성심장질환")]
    other=[r for i,r in enumerate(diag) if i not in (0,2,5) and (i==1 or r[1]!="원본상 0")]
    other.extend(r for r in life if r[1]!="원본상 0" or r[0] in ("질병수술","상해수술","질병입원","질병사망"))
    def amount(v):
        return v+"만원" if _number(v) is not None else v
    other=[[a,amount(v),b] for a,v,b in other]
    covw=[234,133,CW-367]
    vp=chunk_rows(other,covw,248,37,continuation_limit=480)
    plans=[]
    for key in SECTION_KEYS:
        if key not in selected:continue
        n=len(cp) if key=="contracts" else len(vp) if key=="coverage" else 1
        plans.extend((key,i) for i in range(n))
    total=len(plans)
    locations={}
    for i,(key,_) in enumerate(plans,1):locations.setdefault(key,[]).append(i)
    def cover(num):
        tx('PERSONAL INSURANCE PORTFOLIO',L,36,9,'Bold',N)
        line(L,58,R,G,.9)
        tx('소중한 일상을 지키는 든든한 준비',L,140,13,'Regular',G)
        tx('나의 보험관리',L,182,40,'Serif',N)
        tx('포트폴리오',L,245,40,'Serif',N)
        line(L,319,L+46,G,1.7)
        tx('가입부터 보험금 청구, 그리고 지속적인 관리까지.',L,343,13,'Regular',M)
        fields('고객명',customer_label,L,417,CW*.55)
        fields('작성 기준',as_of,L+CW*.61,417,CW*.39)
        fields('담당자',staff,L,479,CW*.55)
        fields('담당자 연락처',phone,L+CW*.61,479,CW*.39)
        visible=[(k,SECTION_NAMES[k]) for k in SECTION_KEYS if k in locations and k!='cover']
        if visible:section('이 책자의 구성',560)
        for i,(k,label) in enumerate(visible):
            x=L+(CW/2 if i>=4 else 0); yy=590+(i-4 if i>=4 else i)*25
            loc=locations[k]; n=f"{loc[0]:02d}" if len(loc)==1 else f"{loc[0]:02d}-{loc[-1]:02d}"
            tx(n,x,yy,9,'Bold',G);p(label,x+39,yy,CW/2-43,9.5,13,'Regular',N)
        line(L,793,R);tx('고객 전용 보험관리 포트폴리오',L,805,8,'Regular',M)
        tx(f'{num:02d} / {total:02d}',R,805,9,'Bold',N,'right');end()
    def letter(num):
        header(num,'LETTER','고객님께 드리는 편지','소중한 선택을 함께해 주셔서 감사합니다.')
        if not handwritten:
            lines=[(customer+" 고객님, 안녕하세요.") if customer else "고객님, 안녕하세요.",
                   "소중한 일상과 가족의 미래를 준비하는 과정에 함께할 수 있어 감사드립니다.",
                   "준비하신 보험의 내용을 한눈에 확인하고, 필요한 순간 쉽게 찾아보실 수 있도록 이 자료를 정리했습니다.",
                   "앞으로도 생활의 변화에 맞춰 보장을 점검하고, 보험금 청구나 계약 관련 궁금한 점이 생기면 함께 확인하겠습니다.",
                   "늘 건강하고 평안하시기를 바랍니다."]
            y=175
            for text in lines:y+=p(text,L,y,CW,13,22)+22
        sign=(staff+' 드림') if staff else '보험 담당자 드림'
        size=17
        while size>9 and pdfmetrics.stringWidth(sign,fonts['Serif'],size)>CW: size-=.5
        tx(sign,R,732,size,'Serif',N,'right')
        end()
    def contracts_page(num,index):
        header(num,'CONTRACTS','나의 보험 가입현황'+(' (계속)' if index else ''),f'조회일 {source_date} / 납입 추정 기준월 {basis}')
        if not index:
            metric('전체 보험 계약',f'{len(contracts)}건',L,159,150,f"납입 중 {counts[ACTIVE]}건")
            vline(L+159,163,225); metric('현재 월 납입 보험료',summary,L+175,159,175,'완납 등 제외')
            vline(L+359,163,225); metric('완납 계약',f'{counts[PAID]}건',L+375,159,100,f'완납 추정 {counts[ESTIMATED]}건')
            line(L,242,R,G,.65);section('계약별 보험료 및 납입 계획',265)
        else:section('계약별 보험료 및 납입 계획 (계속)',159)
        part=cp[index]
        tbl(L,293 if not index else 189,cw,['보험사 / 상품명','월 보험료','납입 현황 / 횟수','납입 / 보장 종료'],[r for r,h in part],heights=[h for r,h in part],sz=10.2)
        if not part: p('확인할 계약 정보가 없습니다.',L,342,CW,11,17)
        if not index:
            section('보험료 관리 메모',570)
            checkbox('갱신 시 보험료 변경 가능성 확인',L,604,CW)
            checkbox('납입 완료 예정일 및 계약 유지 상태 확인',L,630,CW)
            ruled(684,3,25)
        footer_note('※ 월 납입 합계는 현재 납입 중인 계약만 반영합니다. 완납 추정, 납입면제, 일시납, 확인 필요 등은 제외되며, 실제 납입 및 갱신 조건은 보험사 자료를 확인합니다.',753)
        end()
    def coverage_page(num,index):
        header(num,'COVERAGE','나의 핵심 보장'+(' (계속)' if index else ''),'큰 질병부터 일상 치료까지, 주요 가입금액을 확인합니다.')
        if not index:
            section('3대 질병 진단비',158)
            for i,(name,value,_) in enumerate(primary):
                y=189+i*65
                tx(name,L,y,11,'Bold',N);tx(amount(value),R,y-3,20,'Bold',N,'right')
                line(L,y+39,R,D,.6)
            section('생활 및 치료 보장 / 기타 담보',388)
        else:section('생활 및 치료 보장 / 기타 담보 (계속)',159)
        part=vp[index]
        tbl(L,415 if not index else 189,covw,['보장 항목','가입금액','비고'],[r for r,h in part],heights=[h for r,h in part],sz=10.2)
        if not part:p('추가 확인할 보장 정보가 없습니다.',L,465,CW,11,17)
        unmapped=sum(not r.get('targets') and not r.get('summary_excluded') for r in parsed.get('details',[]))
        note='※ 원본 분류별 가입금액 합계이며 실제 지급보험금이 아닙니다. 중복·통합한도, 공제, 면책 등 개별 계약 조건을 확인합니다. 원본상 0 및 미확인 담보는 임의 추정하지 않습니다.'
        if unmapped:note+=f' 미분류 {unmapped}건은 원본 확인이 필요합니다.'
        footer_note(note,720);end()
    def review(num):
        # 05 combine design and review.
        header(num,'REVIEW','보험관리 계획 및 점검','가입 시 상담한 내용과 이후 보장 점검 결과를 함께 남깁니다.')
        section('고객님과 함께 확인한 사항',159)
        for i,s in enumerate(['우선적으로 준비하고 싶은 보장','현재 보험료 부담 및 유지 가능성','가족·직업·생활 변화','추가 확인이 필요한 계약 및 보장']):
            checkbox(s,L+(i%2)*CW/2,193+(i//2)*30,CW/2-8)
        section('이번 보험을 준비한 이유',269)
        if design_note:
            p(_clean(design_note)[:240],L,301,CW,10.5,15)
            ruled(377,2,28)
        else:
            ruled(305,5,28)
        section('정기 점검 기록',454)
        tbl(L,480,[90,275,128],['점검일','주요 확인 사항 및 상담 내용','다음 점검 / 후속 조치'],[('','','')]*4,heights=[43]*4)
        section('추가 메모',702);ruled(736,2,26)
        end()
    def claim_guide(num):
        # 06 action-oriented claims guidance + required examples.
        header(num,'CLAIMS','보험금 청구 가이드','치료나 사고가 발생했을 때 필요한 정보를 확인하고 담당자와 상담하세요.')
        for i,(title,body) in enumerate([
         ('진료 및 치료','필요한 치료를 받으시고 진료 내역을 확인해 주세요.'),
         ('가입 계약 확인','보장 여부와 청구 대상 계약을 보험사 또는 담당자와 확인합니다.'),
         ('서류 준비 및 접수','보험사 안내에 맞는 서류를 준비하여 공식 경로로 접수합니다.'),
         ('처리 결과 확인','접수번호와 처리 결과를 기록하고 추가 요청을 확인합니다.')]):
            y=157+i*52
            tx(f'{i+1:02d}',L,y,20,'Serif',G)
            tx(title,L+46,y,13,'Bold',N)
            p(body,L+46,y+20,CW-46,10.5,15)
            if i<3:line(L+46,y+46,R,D,.5)
        section('상황별 서류 예시',382)
        tbl(L,410,[105,388],['상황','확인할 서류 예시'],[
         ('통원 / 약제','진료비 영수증, 세부산정내역서, 처방전 등'),
         ('입원','입퇴원확인서, 진료비 영수증 및 세부내역서 등'),
         ('수술','수술명 및 수술일을 확인할 수 있는 서류 등'),
         ('진단','진단서 및 진단 근거 자료 등'),
         ('사고 / 상해','사고 및 진료 관련 자료 등')],heights=[38]*5,sz=10.4)
        section('이럴 때 담당자에게 연락해 주세요',652)
        p('입원·수술·중대한 질병 진단, 사고가 발생했거나 어떤 보험으로 청구해야 할지 궁금할 때 편하게 연락해 주세요.',L,679,CW,11,17)
        footer_note('※ 위 내용은 참고용 서류 예시입니다. 보험사·사고 유형별로 요구 서류가 다르므로 발급 전 해당 보험사의 공식 안내를 확인하세요.',749)
        end()
    def claim_record(num):
        # 07 combined claims management filling.
        header(num,'RECORD','보험금 청구 및 수령 기록','접수부터 지급 결과까지 기록해 두면 향후 확인이 편리합니다.')
        fields('고객명',customer_label,L,157,CW*.48)
        fields('기록 기간','',L+CW*.54,157,CW*.46)
        section('청구 및 지급 내역',232)
        tbl(L,260,[67,85,131,105,105],['청구일','보험사','청구 사유','수령액 (원)','진행 / 지급일'],[('','','','','')]*7,heights=[41]*7,sz=10)
        section('추가 서류 및 처리 메모',593)
        ruled(633,4,29)
        footer_note('※ 청구 중인 건과 지급이 완료된 건을 구분하여 작성해 주세요.',755)
        end()
    def advisor(num):
        # 08 advisor + contract change.
        header(num,'CONTACT','나의 보험 담당자','가입의 순간뿐 아니라 필요할 때 함께하겠습니다.')
        line(L,158,R,G,.8)
        tx('보험 담당자',L,179,10,'Bold',G)
        shown=staff or '보험 담당자'
        sz=34
        while sz>9 and pdfmetrics.stringWidth(shown,fonts['Serif'],sz)>CW:sz-=1
        tx(shown,L,204,sz,'Serif',N)
        line(L,259,R,G,.8)
        fields('소속',_clean(profile.get('organization')),L,288,CW*.48);fields('연락처',phone,L+CW*.54,288,CW*.46)
        fields('이메일 / 카카오톡',_clean(profile.get('channel')),L,351,CW*.48);fields('상담 가능 시간','',L+CW*.54,351,CW*.46)
        section('이런 변화가 있을 때 함께 확인해요',436)
        for i,(title,body) in enumerate([
         ('연락처 / 주소 변경','보험 관련 안내를 받을 수 있도록 등록 정보를 확인합니다.'),
         ('직업 / 운전 / 생활 변화','계약 내용에 영향을 주는 변경이 있는지 확인합니다.'),
         ('납입 방식 / 계좌 변경','변경 후 보험료가 정상적으로 납입되는지 확인합니다.'),
         ('가족 / 건강 / 경제 상황 변화','필요한 보장 점검과 상담이 있을 때 연락해 주세요.')]):
            y=466+i*48
            tx(title,L,y,11,'Bold',N);p(body,L+156,y-1,CW-156,10.4,15)
            line(L,y+37,R,D,.5)
        tx('늘 고객님의 곁에서 함께하겠습니다.',L,696,19,'Serif',N)
        footer_note('※ 변경 절차와 계약 후 알릴 의무는 개별 계약 및 보험사의 안내를 확인합니다.',753)
        end()
    functions={"cover":cover,"letter":letter,"review":review,"claim_guide":claim_guide,"claim_record":claim_record,"advisor":advisor}
    for num,(key,index) in enumerate(plans,1):
        if key=="contracts":contracts_page(num,index)
        elif key=="coverage":coverage_page(num,index)
        else:functions[key](num)
    c.save()
    return stream.getvalue(),total
