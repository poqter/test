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
from modules.shared.report_fonts import coverage_fonts, pdf_text

SECTIONS = (
    ("cover", "고객 전용 표지"),
    ("letter", "고객님께 드리는 편지"),
    ("contents", "목차 및 보험관리 안내"),
    ("contracts", "전체 보험 가입현황"),
    ("diagnosis", "핵심 보장 요약 - 진단비"),
    ("life", "핵심 보장 요약 - 생활 및 치료 보장"),
    ("purpose", "이번 보험을 설계한 이유"),
    ("payments", "보험료 납입 일정"),
    ("claim_steps", "보험금 청구 절차"),
    ("claim_docs", "상황별 보험금 청구 서류"),
    ("claim_cases", "보험 혜택을 확인하는 순간"),
    ("changes", "보험 이용 및 계약 변경 안내"),
    ("claim_log", "보험금 청구 기록"),
    ("claim_detail", "보험금 처리 상세 기록"),
    ("review", "정기 보장점검 기록"),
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
        pending = key in missing or len(v) != len(parsed.get("contracts", [])) or any(x is None for x in numbers)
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

class Layout:
    def __init__(self):
        self.reg,self.bold=coverage_fonts()
        self.y=0
        self.c=None
    def p(self,text,width,size=10,bold=False,color=INK):
        style=ParagraphStyle("portfolio",fontName=self.bold if bold else self.reg,
             fontSize=size,leading=size*1.5,textColor=color,wordWrap="CJK",splitLongWords=True)
        return Paragraph(escape(_clean(text)),style)
    def height(self,text,width,size=10,bold=False):
        return self.p(text,width,size,bold).wrap(width,1000)[1]
    def text(self,text,x,y,width=WIDTH,size=10,bold=False,color=INK):
        p=self.p(text,width,size,bold,color)
        _,h=p.wrap(width,1000)
        p.drawOn(self.c,x,H-y-h)
        return y+h
    def rect(self,x,y,w,h,color):
        self.c.setFillColor(color)
        self.c.rect(x,H-y-h,w,h,fill=1,stroke=0)
    def line(self,x,y,x2,color=LINE):
        self.c.setStrokeColor(color);self.c.setLineWidth(.65)
        self.c.line(x,H-y,x2,H-y)
    def start(self,title,subtitle,index,total,key):
        self.c.setTitle("고객 보험관리 포트폴리오")
        if key=="cover":
            self.rect(0,0,W,34,NAVY)
            self.y=85
            return
        self.text("PERSONAL INSURANCE PORTFOLIO",L,40,size=8,bold=True,color=MUTED)
        self.line(L,58,R)
        self.y=self.text(title,L,76,size=25,bold=True,color=NAVY)+6
        self.y=self.text(subtitle,L,self.y,size=11,color=MUTED)+17
        self.line(L,800,R)
        self.text("고객 전용 보험관리 포트폴리오",L,807,size=8,color=MUTED)
        self.c.setFillColor(MUTED);self.c.setFont(self.reg,8)
        self.c.drawRightString(R,H-818,f"{index:02d} / {total:02d}")
    def h(self,title):
        self.y+=8
        self.rect(L,self.y+2,3,15,GOLD)
        self.y=self.text(title,L+10,self.y,WIDTH-10,13,True,NAVY)+8
    def paragraph(self,text,size=11,space=10):
        self.y=self.text(text,L,self.y,size=size)+space
    def note(self,text):
        h=self.height(text,WIDTH-22,9)+18
        self.rect(L,self.y,WIDTH,h,LIGHT);self.rect(L,self.y,2,h,GOLD)
        self.text(text,L+10,self.y+8,WIDTH-22,9,color=MUTED)
        self.y+=h+8
    def blanks(self,n,step=23):
        for _ in range(n):
            self.y+=step;self.line(L,self.y,R,MUTED)
        self.y+=6
    def checks(self,items):
        for text in items:
            self.c.setStrokeColor(MUTED)
            self.c.rect(L,H-self.y-12,9,9,fill=0,stroke=1)
            self.y=self.text(text,L+16,self.y,WIDTH-16,10)+6
    def fields(self,items):
        gap=12; w=(WIDTH-gap*(len(items)-1))/len(items)
        height=0
        for i,(label,val) in enumerate(items):
            x=L+i*(w+gap)
            yy=self.text(label,x,self.y,w,9,True,MUTED)+3
            yy=self.text(val or " ",x+2,yy,w-4,11,color=NAVY)
            height=max(height,yy-self.y+7,36)
        for i in range(len(items)):
            x=L+i*(w+gap);self.line(x,self.y+height,x+w,MUTED)
        self.y+=height+8
    def row_height(self,row,widths,min_h):
        return max(min_h,max(self.height(v,w-12,10) for v,w in zip(row,widths))+12)
    def table(self,headers,rows,widths,min_h=32):
        hh=max(31,max(self.height(v,w-12,9,True) for v,w in zip(headers,widths))+12)
        self.rect(L,self.y,WIDTH,hh,LIGHT)
        x=L
        for v,w in zip(headers,widths):
            self.text(v,x+6,self.y+6,w-12,9,True,NAVY);x+=w
        self.y+=hh;self.line(L,self.y,R,MUTED)
        for row in rows:
            rh=self.row_height(row,widths,min_h);x=L
            for v,w in zip(row,widths):
                self.text(v,x+6,self.y+6,w-12,10);x+=w
            self.y+=rh;self.line(L,self.y,R)
        self.y+=9

@dataclass
class Page:
    key: str
    title: str
    subtitle: str
    draw: object

def _table_pages(layout,key,title,subtitle,headers,rows,ratios,min_rows,note,metrics=(),min_height=32):
    widths=[WIDTH*r for r in ratios]
    # Bound each page by actual wrapped row height, not only row count.
    # Leave generous space for headers, metadata, and the footer note.
    limit=415 if metrics else 475
    chunks=[];part=[];used=0
    for row in rows:
        # Source product names may be unusually long. Keep readable content and
        # explicitly direct users to the original if a single cell is extreme.
        cleaned=[]
        for v,w in zip(row,widths):
            s=_clean(v)
            if layout.height(s,w-12,10)>210:
                while len(s)>1 and layout.height(s+" ... (원본 확인)",w-12,10)>200:
                    s=s[:max(1,int(len(s)*.85))]
                s+=" ... (원본 확인)"
            cleaned.append(s)
        h=layout.row_height(cleaned,widths,min_height)
        if part and used+h>limit:
            chunks.append(part);part=[];used=0
        part.append(cleaned);used+=h
    if part or not chunks:chunks.append(part)
    if len(chunks)==1:
        for _ in range(max(0,min_rows-len(chunks[0]))):
            if used+min_height>limit:break
            chunks[0].append([""]*len(headers));used+=min_height
    output=[]
    for i,piece in enumerate(chunks):
        def draw(a,piece=piece):
            if metrics:a.fields(metrics)
            a.table(headers,piece,widths,min_height)
            a.note(note)
        output.append(Page(key,title+(" (계속)" if i else ""),subtitle,draw))
    return output

def build_portfolio_pdf(parsed, profile=None, selected_sections=None, *, as_of=None, design_note=""):
    """Return (PDF bytes, actual page count). All inputs are read-only."""
    profile=profile or {}
    keys=SECTION_KEYS if selected_sections is None else tuple(selected_sections)
    if not keys or set(keys)-set(SECTION_KEYS):
        raise ValueError("출력할 속지를 한 개 이상 선택해 주세요.")
    selected=set(keys)
    name=_clean(profile.get("display_name"));title=_clean(profile.get("position_name"))
    staff=" ".join(x for x in (name,title) if x)
    customer=_clean(parsed.get("customer_name")) or "고객"
    as_of=str(as_of or today_kst())
    source_date=_clean(parsed.get("source_date")) or "원본 기준"
    basis=_clean(parsed.get("calculation_month")) or as_of[:7]
    contracts=list(parsed.get("contracts",[]))
    summary,counts=monthly_summary(contracts)
    # Exact established premium logic, including payment waiver, one-time, future and unknown states.
    paid=counts[PAID];estimated=counts[ESTIMATED]
    unmapped=sum(not bool(r.get("targets")) for r in parsed.get("details",[]))
    diag,life=_coverage_rows(parsed)
    layout=Layout()
    plans=defaultdict(list)
    def add(key,title,subtitle,fn):plans[key].append(Page(key,title,subtitle,fn))
    def cover(a):
        a.rect(L,90,36,36,NAVY);a.text("P",L+11,91,28,22,True,white)
        a.text("PERSONAL INSURANCE PORTFOLIO",L+48,100,WIDTH-48,9,True,NAVY)
        a.line(L,150,R)
        a.text("고객 전용",L,198,size=14,bold=True,color=GOLD)
        a.text("나의 보험관리",L,230,size=39,bold=True,color=NAVY)
        a.text("포트폴리오",L,284,size=39,bold=True,color=NAVY)
        a.text("소중한 일상을 지키는 든든한 준비, 함께하는 관리.",L,365,size=15,color=MUTED)
        a.y=455
        a.fields([("고객명",customer)])
        a.fields([("작성 기준일",as_of)])
        a.fields([("담당자",staff)])
        a.line(L,776,R);a.text("보험 가입현황 · 보장 요약 · 보험금 청구 · 사후관리",L,785,size=9,color=MUTED)
    add("cover","","",cover)
    def letter(a):
        for t in (
            f"{customer} 고객님, 안녕하세요.",
            "소중한 일상과 가족의 미래를 준비하는 과정에 함께할 수 있어 감사드립니다.",
            "보험은 가입하는 순간보다 실제로 도움이 필요한 순간에 그 가치가 더욱 분명해진다고 생각합니다. 준비하신 보험의 내용을 한눈에 확인하고, 필요한 때 쉽게 찾아볼 수 있도록 이 자료를 정리했습니다.",
            "앞으로도 생활의 변화에 맞춰 보장을 점검하고, 보험금 청구나 계약 관련 궁금한 점이 생기면 함께 확인하겠습니다.",
            "언제든 편하게 연락해 주세요. 고객님의 소중한 선택이 오랫동안 든든한 준비로 남을 수 있도록 성실하게 돕겠습니다.",
            "늘 건강하고 평안하시기를 바랍니다.",
        ):a.paragraph(t,13,16)
        a.line(L,a.y+14,R);a.y+=28
        a.text((staff+" 드림") if staff else "보험 담당자 드림",L+WIDTH/2,a.y,WIDTH/2,16,True,NAVY)
    add("letter","고객님께 드리는 편지","소중한 선택을 함께해 주셔서 감사합니다.",letter)
    locations={}
    def contents(a):
        for k,label in SECTIONS:
            if k not in locations or k=="contents":continue
            nums=locations[k];page=f"{nums[0]:02d}" if len(nums)==1 else f"{nums[0]:02d}-{nums[-1]:02d}"
            a.text(page,L,a.y,55,10,True,GOLD)
            yy=a.text(label,L+60,a.y,WIDTH-60,11)
            a.y=max(a.y+27,yy+8);a.line(L,a.y-4,R)
        a.note("선택한 속지만 표시됩니다. 실제 보험증권은 별첨하여 보관하세요. 보장 및 보험금 지급 조건은 해당 보험증권과 약관을 확인합니다.")
    add("contents","보험관리 안내","필요할 때 원하는 내용을 빠르게 찾아보세요.",contents)
    plans["contracts"]=_table_pages(layout,"contracts","전체 보험 가입현황",
        f"조회일 {source_date} / 납입 추정 기준월 {basis}",
        ["보험사 / 상품명","가입일","월 보험료 (원)","납입 / 보장기간","납입 상태"],
        [[_contract_name(c),c.get("start") or "",_premium(c),f'{c.get("payment_count") or UNKNOWN} / {c.get("coverage_period") or UNKNOWN}',payment_status(c)] for c in contracts],
        [.33,.15,.17,.22,.13],7,
        "월 납입 합계는 기존 보장분석과 동일하게 납입 중인 계약만 반영합니다. 완납 추정·납입면제·일시납·확인 필요 등은 제외하며, 실제 납입 상태와 다를 수 있습니다.",
        [("계약 수",str(len(contracts))),("현재 월 납입 합계",summary),("완납 / 완납 추정",f"{paid} / {estimated}건")],32)
    coverage_note="원본 분류별 가입금액 합계이며 지급보험금이 아닙니다. 0은 원본 기준입니다. 확인 필요 담보는 금액을 추정하지 않았습니다."
    if unmapped:coverage_note+=f" 자동 미분류 {unmapped}건은 합계에 포함되지 않습니다. 기존 보장분석의 미분류 상세에서 확인하세요."
    for key,label,subtitle,rows in (("diagnosis","나의 핵심 보장","진단비 중심으로 주요 보장을 확인합니다.",diag),
                                  ("life","나의 생활·치료 보장","수술, 입원, 실손, 상해 등 가입한 보장을 확인합니다.",life)):
        plans[key]=_table_pages(layout,key,label,subtitle,
            ["보장 항목","가입금액 합계 (만원)","조건 / 참고"],rows,[.46,.29,.25],7 if key=="diagnosis" else 9,coverage_note,
            [("피보험자",customer),("조회일",source_date)],32)
    def purpose(a):
        a.h("고객님의 우선순위")
        a.checks(["중대한 질병 대비","수술·입원 등 치료비 대비","가족의 경제적 안정","유지 가능한 보험료","기존 보장의 부족한 부분 보완"])
        a.h("기존 보장에서 확인한 부분");a.blanks(3)
        a.h("이번에 준비한 핵심 보장 및 설계 이유")
        if design_note:a.paragraph(design_note,11,8)
        a.blanks(4)
        a.h("추가 점검이 필요한 부분");a.blanks(2)
    add("purpose","이번 보험을 설계한 이유","가입 목적과 보완 내용을 직접 기록합니다.",purpose)
    plans["payments"]=_table_pages(layout,"payments","보험료 납입 일정",
        f"현재 월 납입 합계 {summary} / 납입 추정 기준월 {basis}",
        ["보험사 / 상품","월 보험료 (원)","납입횟수 (추정)","납입완료 예정 / 상태"],
        [[_contract_name(c),_premium(c),c.get("payment_count") or UNKNOWN,f'{_payment_year(c)} / {payment_status(c)}'] for c in contracts],
        [.37,.20,.18,.25],7,
        "납입횟수와 금액은 원본과 선택한 기준월에 따른 추정이며 실제 납입 내역과 다를 수 있습니다. 정확한 납입완료일·갱신보험료는 보험사 확인 후 기록하세요.",
        [("향후 납입완료 예정일 / 추가 기록","")],32)
    def claim_steps(a):
        for i,(t,b) in enumerate([
            ("진료 및 치료를 먼저 받으세요","필요한 치료를 지체하지 말고 진단·수술·입원 등 치료 내용을 확인합니다."),
            ("계약과 보장 여부를 확인하세요","보험증권·약관과 보험사 안내를 확인합니다."),
            ("필요한 서류를 준비하세요","의료기관 서류 및 보험사 청구 양식 등을 준비합니다."),
            ("보험사에 청구하세요","해당 보험사의 공식 접수 방법을 확인합니다."),
            ("처리 결과를 확인하세요","접수번호와 지급 결과를 보관하고 추가 요청을 확인합니다.")],1):
            a.h(f"{i:02d}   {t}");a.paragraph(b,11,9)
        a.note("보험금 지급 여부는 해당 계약의 약관 및 보험사 심사에 따라 결정됩니다.")
    add("claim_steps","보험금 청구 가이드","병원 진료 이후 보험금이 궁금할 때 이렇게 준비하세요.",claim_steps)
    def docs(a):
        a.h("청구 기본 서류")
        a.checks(["보험금 청구서 및 관련 동의서","청구인 본인확인·지급계좌 관련 자료 (필요 시)","대리 청구 또는 가족관계 증빙 자료 (해당 시)"])
        a.h("치료 상황별 서류 예시")
        a.table(["청구 상황","확인할 서류 예시"],[
            ["외래 / 통원","진료비 영수증, 진료비 세부산정내역서, 처방전 등"],
            ["약제비","약국 영수증, 처방전 등"],
            ["입원","입퇴원확인서, 진단서, 진료비 영수증·세부내역서 등"],
            ["수술","수술확인서 또는 진단서 (수술명·수술일 확인) 등"],
            ["암 진단","진단서, 조직검사 결과지 등 진단 근거 자료"],
            ["뇌·심장 진단","진단서, 검사 결과지 등 진단 근거 자료"]],[WIDTH*.28,WIDTH*.72],36)
        a.note("서류 발급 전 보험사별 최신 구비서류를 확인하세요. 참고: 한화생명 소비자포털 구비서류 안내. 실제 제출 서류는 보험사와 사고 유형에 따라 다릅니다.")
    add("claim_docs","상황별 청구 서류","자주 사용되는 서류 예시입니다. 발급 전 필요 여부를 확인하세요.",docs)
    def cases(a):
        for t,b in [("통원·약 처방","영수증과 관련 내역을 보관하고 실손 등 해당 담보를 확인합니다."),
                    ("입원·수술","진단명, 입퇴원일, 수술명·수술일이 확인되는 자료를 준비합니다."),
                    ("암·뇌·심장 진단","진단 근거 자료와 가입한 담보의 지급 조건을 확인합니다."),
                    ("상해·교통사고","안전 확보와 치료를 우선하고 관련 기록과 해당 보장을 확인합니다.")]:
            a.h(t);a.paragraph(b)
        a.h("청구 전 메모");a.fields([("진료일 / 사고일",""),("의료기관","")]);a.blanks(3)
        a.note("개인정보가 포함된 자료는 안전하게 보관하고 공식 청구 경로를 이용하세요.")
    add("claim_cases","보험 혜택을 확인하는 순간","치료나 사고가 발생했을 때 확인할 사항입니다.",cases)
    def changes(a):
        for t,b in [("연락처·주소 변경","계약 관련 안내를 놓치지 않도록 보험사의 등록정보를 확인합니다."),
                    ("직업·직무·운전 변화","계약 후 알릴 의무가 적용되는 변경인지 약관과 보험사를 확인합니다."),
                    ("결제수단 및 납입계좌 변경","보험료가 정상 출금되는지 확인합니다."),
                    ("가족·소득·생활 변화","필요한 보장과 보험료 부담, 수익자 등 계약 내용을 점검합니다.")]:
            a.h(t);a.paragraph(b)
        a.h("함께 확인하면 좋을 사항")
        a.checks(["보험료 납입 및 계약 유지 상태","갱신 시점과 보험료 변동 여부","보험 만기 및 납입완료 예정일","계약자·피보험자·수익자 등록 내용"])
        a.note("계약별 알릴 의무 및 변경 절차는 다를 수 있습니다. 해당 보험사의 최신 안내와 약관이 기준입니다.")
    add("changes","보험 이용 및 계약 변경 안내","생활에 변화가 생기면 보험계약도 함께 확인하세요.",changes)
    def claim_log(a):
        a.fields([("고객명",customer),("기록 기간","")])
        a.table(["청구일","보험사","청구 사유","수령금액 (원)","처리 상태"],[[""]*5 for _ in range(11)],
                [WIDTH*x for x in (.16,.19,.28,.20,.17)],32)
        a.fields([("수령금액 합계 (원)","")]);a.note("청구 중인 건과 지급 완료된 건을 구분해 기재하세요.")
    add("claim_log","보험금 청구 기록","접수한 보험금과 처리 결과를 한곳에 기록하세요.",claim_log)
    def claim_detail(a):
        for i in range(1,4):
            a.h(f"청구 건 {i}")
            a.fields([("보험사",""),("접수일 / 접수번호","")])
            a.fields([("청구 사유",""),("지급일 / 지급금액","")])
            a.blanks(2,17)
    add("claim_detail","보험금 처리 상세 기록","추가 서류 요청과 지급 결과를 따로 정리합니다.",claim_detail)
    def review(a):
        a.h("점검 항목");a.checks(["현재 보험료와 유지 상태","핵심 보장과 보장기간","갱신 및 납입완료 예정","생활·가족·직업의 변화","추가 확인 또는 변경 사항"])
        a.h("점검 이력");a.table(["점검일","주요 확인 내용","후속 조치 / 다음 점검"],[[""]*3 for _ in range(6)],[WIDTH*x for x in (.19,.43,.38)],34)
        a.h("추가 메모");a.blanks(2)
    add("review","정기 보장점검 기록","생활 변화에 맞춰 보험을 점검합니다.",review)
    def advisor(a):
        a.rect(L,a.y,WIDTH,104,LIGHT);a.rect(L,a.y,WIDTH,2,NAVY)
        a.text("보험 담당자",L+17,a.y+14,WIDTH-34,11,True,GOLD)
        a.text(staff or "담당자 정보",L+17,a.y+33,WIDTH-34,23,True,NAVY)
        a.y+=120
        a.fields([("소속",profile.get("organization")),("연락처",profile.get("phone"))])
        a.fields([("카카오톡 / 이메일",profile.get("channel")),("상담 가능 시간","")])
        a.h("담당자와 함께 확인할 수 있는 내용")
        a.checks(["가입한 보험의 계약 및 보장 내용","보험금 청구에 필요한 서류와 접수 방법","보험료 및 납입 일정","생활 변화에 따른 계약 점검"])
        a.y+=20;a.line(L,a.y,R);a.y+=18
        a.text("가입 이후에도, 고객님의 곁에서 함께하겠습니다.",L,a.y,size=21,bold=True,color=NAVY)
    add("advisor","나의 보험 담당자","보험에 관한 궁금한 점이 생기면 편하게 연락해 주세요.",advisor)
    ordered=[p for k in SECTION_KEYS if k in selected for p in plans[k]]
    for i,p in enumerate(ordered,1):locations.setdefault(p.key,[]).append(i)
    stream=BytesIO()
    layout.c=canvas.Canvas(stream,pagesize=A4,pageCompression=1)
    for i,p in enumerate(ordered,1):
        layout.start(p.title,p.subtitle,i,len(ordered),p.key)
        p.draw(layout)
        if p.key!="cover" and layout.y>792:
            raise ValueError("출력 내용이 A4 페이지 범위를 초과했습니다. 선택한 속지와 원본 자료를 확인해 주세요.")
        layout.c.showPage()
    layout.c.save()
    return stream.getvalue(),len(ordered)
