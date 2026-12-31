"""A4 certificate delivery. Render only chosen pages from read-only analyzer results."""

from __future__ import annotations

from io import BytesIO
from math import isfinite

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

from modules.consultation.coverage_payments import (
    ACTIVE,
    ESTIMATED,
    PAID,
    SINGLE,
    UNKNOWN,
    WAIVED,
    monthly_summary,
    payment_status,
)
from modules.consultation.signature_art import (
    DEFAULT_DESIGN,
    DESIGNS,
    H,
    L,
    R,
    SignatureArt,
    X,
    clay,
    glint,
    gold,
    ink,
    navycover,
    pale,
    rich,
    rule,
    slate,
    teal,
)
from modules.shared.local_time import today_kst
from modules.shared.report_fonts import pdf_text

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

MAIN = ("일반암", "뇌혈관", "허혈성심장질환")
MEDICAL = ("질병입원(실손)", "질병통원(실손)", "상해입원(실손)", "상해통원(실손)")
LABELS = {
    "일반암": "일반암",
    "뇌혈관": "뇌혈관질환",
    "허혈성심장질환": "허혈성심장질환",
    "유사암": "유사암 진단비",
}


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
    missing = {
        target
        for record in parsed.get("details", [])
        if record.get("brief_amount_missing")
        for target in record.get("targets", [])
    }
    by_label = {}
    for item in parsed.get("coverages", []):
        key = item.get("label")
        v = list(item.get("values", []))
        numbers = [_number(x) for x in v]
        # Classified medical cells already carry the pending state. A verified
        # manual amount must survive even if its original detail was blank.
        unresolved = key in missing and not item.get("kb_medical_detail")
        pending = unresolved or len(v) != len(parsed.get("contracts", [])) or any(x is None for x in numbers)
        total = sum(x for x in numbers if x is not None)

        shown = UNKNOWN if pending or not numbers else _money(total) + "만원" if total else "없음"
        if key in by_label:
            shown = UNKNOWN
        companies = tuple(
            dict.fromkeys(
                _clean(c.get("company"))
                for c, num in zip(parsed.get("contracts", []), numbers)
                if num and c.get("company")
            )
        )
        by_label[key] = (_clean(LABELS.get(key, item.get("display") or key)), shown, companies)
    return by_label


def _companies(names):
    names = tuple(dict.fromkeys(names))
    if not names:
        return ""
    return names[0] + (f" 외 {len(names) - 1}곳" if len(names) > 1 else "")


def _staff(profile):
    return " ".join(s for s in (_clean(profile.get("display_name")), _clean(profile.get("position_name"))) if s)


def _canvas(stream, design, label):
    if design not in DESIGNS:
        raise ValueError("사용할 수 없는 표지 디자인입니다.")
    c = Canvas(stream, pagesize=A4, pageCompression=1, lang="ko-KR")
    c.setTitle("나의 보험관리 포트폴리오 · " + label)
    c.setAuthor("HWARANG WORKSPACE")
    c.setSubject("VIP Signature Edition · " + design + " · " + DESIGNS[design])
    c.setViewerPreference("DisplayDocTitle", "true")
    c.setViewerPreference("PrintScaling", "/None")
    c.setLineCap(1)
    c.setLineJoin(1)
    return c


def _paginate(rows, first, following):
    pages = [[]]
    left = first
    for row, height in rows:
        if pages[-1] and height > left:
            pages.append([])
            left = following
        pages[-1].append((row, height))
        left -= height
    return pages


class _Portfolio(SignatureArt):
    """A single immutable data snapshot, with a private page plan and canvas."""

    def __init__(self, canvas, design, parsed, profile, selected, day, handwritten, design_note):
        super().__init__(canvas, design)
        self.name = _clean(parsed.get("customer_name"))
        self.staff = _staff(profile)
        self.phone = _clean(profile.get("phone"))
        self.org = _clean(profile.get("organization"))
        self.as_of = str(day)
        self.handwritten = handwritten
        self.design_note = _clean(design_note)[:240]
        self.source = _clean(parsed.get("source_date")) or "원본 기준"
        self.basis = _clean(parsed.get("calculation_month")) or self.as_of[:7]
        self.contract_rows = list(parsed.get("contracts", []))
        if "contracts" in selected:
            self.summary, self.counts = monthly_summary(self.contract_rows)
        self.values = _coverage_rows(parsed) if "coverage" in selected else {}
        self.unmapped = sum(
            not row.get("targets") and not row.get("summary_excluded") for row in parsed.get("details", [])
        )
        others = [
            (label, ("원문 확인" if value == UNKNOWN else _companies(companies)), value)
            for key, (label, value, companies) in self.values.items()
            if key not in MAIN + MEDICAL and (value != "없음" or key == "유사암")
        ]
        self.benefits = [others[:3]] + [others[i : i + 14] for i in range(3, len(others), 14)]
        rows = []
        for row in self.contract_rows if "contracts" in selected else ():
            lines = self.wrap(_clean(row.get("product")) or UNKNOWN, 185, 10.15, 11)
            rows.append(((row, lines), 55 + 14 * (len(lines) - 1)))
        self.policy_pages = _paginate(rows, 351, 505)
        self.pages = []
        self.locations = {}
        for key in SECTION_KEYS:
            if key not in selected:
                continue
            count = {"contracts": len(self.policy_pages), "coverage": len(self.benefits)}.get(key, 1)
            self.locations[key] = len(self.pages) + 1
            self.pages.extend((key, i) for i in range(count))
        self.total = len(self.pages)

    def render(self):
        for number, (key, index) in enumerate(self.pages, 1):
            self.number, self.index = number, index
            self.c.setLineCap(1)
            self.c.setLineJoin(1)
            anchor = f"page-{self.number}"
            self.c.bookmarkPage(anchor, fit="Fit")
            self.c.addOutlineEntry(SECTION_NAMES[key] + (" (계속)" if self.index else ""), anchor, 0)
            getattr(self, key)()
            if key != "cover":
                self.footer()
            self.c.showPage()
        self.c.save()

    def wrap(self, s, width, size, limit):
        lines = []
        line = ""
        for ch in s:
            if self.tw(line + ch, "K", size) > width:
                lines.append(line.rstrip())
                if len(lines) == limit:
                    lines[-1] = lines[-1][:-8] + "… (원본 확인)"
                    return lines
                line = ""
            line = (line + ch).lstrip()
        return lines + [line] if line else lines

    def link(self, key, x, y, w, h):
        if key in self.locations:
            self.c.linkRect(
                SECTION_NAMES[key],
                f"page-{self.locations[key]}",
                (x, H - y - h, x + w, H - y),
                relative=0,
                thickness=0,
            )

    def footer(self):
        self.hr(783, L, X - 14, pale, 0.5)
        self.hr(783, X + 14, R, pale, 0.5)
        self.tailpiece()
        self.txt(L, 804, "VIP SIGNATURE EDITION", 8.55, "S", clay, t=1.4)
        self.mid(804, "나의 보험관리 포트폴리오", 9.15, "M", slate, 0.18)
        self.rt(804, f"{self.number:02d} / {self.total:02d}", 10, "T", ink)
        self.link("cover", X - 72, 791, 144, 19)

    def title(self, en, ko, desc):
        self.txt(L, 59, f"{self.number:02d}", 15.2, "D", rich, t=0.52)
        self.hr(54.5, L + 29, L + 53, glint, 0.63)
        self.txt(L + 63, 58, en, 9.7, "S", clay, t=1.78)
        self.txt(L - 1, 102, ko + (" (계속)" if self.index else ""), 29.7, "M", ink, t=-0.58, sw=0.32, mw=389)
        if desc:
            self.txt(L, 129, desc, 10.55, "K", slate, t=-0.15, mw=375)
        self.corner(R + 4, 39, scale=0.96, variant=self.number)

    def cover(self):
        self.frame(self.theme)
        self.logo(self.theme, X, 134, 1.05)
        self.mid(204, "VIP SIGNATURE EDITION", 10.4, "S", clay, 2.55)
        self.mid(282, "나의 보험관리", 43.8, "M", navycover, -1.20, sw=0.24)
        self.mid(341, "포트폴리오", 48.6, "M", navycover, -1.02, sw=0.26)
        self.mid(379, "Personal Insurance Portfolio", 21.8, "F", rich, 0.02)
        self.short_ornament(X, 421, 133)
        if self.name:
            self.mid(483, self.name + " 고객님께", 25.5, "M", navycover, 0.6, mw=382)
        else:
            self.hr(486, X - 112, X + 24, gold, 0.54)
            self.txt(X + 34, 483, "고객님께", 19.3, "M", navycover, t=0.38)
        self.mid(526, "필요할 때 바로 펼쳐 보실 수 있도록", 12.6, "M", slate, 0.12)
        self.mid(551, "고객님의 보험을 한 권에 담았습니다.", 12.6, "M", slate, 0.12)
        # Keep the original quiet cover. Accessible contents live on the bookmarks
        # and letter. Without a letter the selected page index is visible here.
        visible = [k for k in self.locations if k != "cover"]
        if "letter" not in self.locations and visible:
            for i, k in enumerate(visible):
                x = X - 161 + 172 * (i % 2)
                y = 592 + 20 * (i // 2)
                self.txt(x, y, f"{self.locations[k]:02d}", 10, "T", rich)
                self.txt(x + 24, y, SECTION_NAMES[k], 9.6, "K", slate, mw=140)
                self.link(k, x, y - 12, 164, 16)
        if self.staff:
            self.mid(671, self.staff + " 드림", 16.5, "M", navycover, 0.43, mw=260)
        else:
            self.txt(X - 101, 668, "담당자", 10.6, "K", slate)
            self.hr(671, X - 29, X + 122, gold, 0.55)
        self.txt(X - 101, 707, "담당자 연락처", 10.6, "K", slate)
        self.mid(705, self.phone, 13, "K", navycover, 0.14, X + 46, mw=147)
        self.hr(710, X - 29, X + 122, gold, 0.55)
        self.mid(759, self.as_of.replace("-", ".  ") + ".", 12.3, "D", clay, 1.36, mw=190)

    def letter(self):
        a, b = L + 2, R - 2
        for x, s in [(a, 1), (b, -1)]:
            self.path([(x, 103), (x, 57), (x + 47 * s, 57)], glint, 0.59)
            self.path([(x + 5 * s, 85), (x + 5 * s, 62), (x + 28 * s, 62)], pale, 0.36)
            self.gleam(x, 57, 5.5, gold, 0.92)
        # A clean correspondence sheet. Only the salutation and closing are typeset.

        self.logo(self.theme, X, 89, 0.81)
        self.mid(145, "A PERSONAL LETTER", 9.25, "S", clay, 2.12)
        if self.name:
            self.mid(194, self.name + " 고객님께", 27.4, "M", ink, 0.53, sw=0.24, mw=410)
        else:
            self.hr(197, X - 126, X + 22, gold, 0.55)
            self.txt(X + 32, 194, "고객님께", 22, "M", ink)
        self.short_ornament(X, 226, 112)
        if not self.handwritten:
            for i, t in enumerate(
                (
                    "소중한 일상과 가족의 미래를 준비하는 과정에",
                    "함께할 수 있어 감사드립니다.",
                    "",
                    "가입하신 보험을 필요할 때 쉽게 찾아보실 수 있도록",
                    "이 책자에 정리했습니다.",
                    "",
                    "생활에 변화가 생기거나 보험금 청구가 필요하실 때",
                    "편하게 연락해 주세요. 함께 확인하겠습니다.",
                    "",
                    "늘 건강하고 평안하시기를 바랍니다.",
                )
            ):
                self.txt(L + 38, 282 + 30 * i, t, 15.3, "M", ink, t=0.12, mw=R - L - 70)
        self.corner(L + 3, 688, -1, -1, 0.89)
        self.rt(660, (self.staff or "보험 담당자") + " 드림", 18.1, "M", ink, 0.40, R - 14, mw=334)
        names = {
            "contracts": "가입 현황",
            "coverage": "핵심 보장",
            "review": "정기 점검",
            "claim_guide": "청구 안내",
            "claim_record": "청구 기록",
            "advisor": "담당자",
        }
        keys = [k for k in names if k in self.locations]
        if keys:
            self.hr(709, L, R, pale, 0.55)
            self.txt(L, 749, "Contents", 18, "F", rich)
            self.line(L + 80, 723, L + 80, 758, pale, 0.5)
            for i, key in enumerate(keys):
                x = L + 88 + (i + 0.5) * (R - L - 88) / len(keys)
                self.mid(735, f"{self.locations[key]:02d}", 11.6, "D", rich, 0.25, x)
                self.mid(754, names[key], 9.8, "K", ink, -0.12, x)
                self.link(key, x - 31, 721, 62, 39)

    def contracts(self):
        self.title(
            "POLICY OVERVIEW",
            "나의 보험 가입 현황",
            f"조회일  {self.source}     /     납입 횟수 산정 기준  {self.basis}",
        )
        counts = self.counts
        if not self.index:
            self.hr(155, L, R, glint, 0.74)
            for x in (L + 205, L + 355):
                self.line(x, 177, x, 237, pale, 0.47)
                self.dia(x, 207, 2.8, gold, True, 0.83, 0.35)
            for x, lab, val, detail, width in [
                (L + 3, "확인된 월 납입액", self.summary, f"납입 중인 {counts[ACTIVE]}건 기준", 192),
                (
                    L + 226,
                    "전체 계약",
                    f"{len(self.contract_rows)}건",
                    f"납입 상태 미확인 {counts[UNKNOWN]}건",
                    126,
                ),
                (L + 376, "완납 계약", f"{counts[PAID]}건", f"완납 추정 {counts[ESTIMATED]}건 별도", 117),
            ]:
                self.txt(x, 183, lab, 11.2, "B", slate, t=-0.18)
                self.txt(x, 221, val, 26.5, "M", ink, t=0.12, mw=width, sw=0.24)
                self.txt(x, 244, detail, 10, "K", slate, t=-0.14, mw=width)
            self.hr(262, L, R, glint, 0.65)
        top = 321 if not self.index else 176
        self.section(top - 19, "계약별 보험료 및 납입 계획")
        p = L + 200
        q = L + 277
        s = L + 373
        self.hr(top, L, R, rich, 0.76)
        self.txt(L + 3, top + 24, "보험사 / 상품명", 10.65, "B", ink)
        self.rt(top + 24, "월 보험료", 10.65, "B", ink, x=p + 54)
        for x, head, below in ((q + 2, "납입 현황", "납입 횟수"), (s + 1, "납입 종료", "보장 기간")):
            self.txt(x, top + 17, head, 10.4, "B", ink)
            self.txt(x, top + 33, below, 10.4, "B", ink)
        y = top + 45
        self.hr(y, L, R, pale, 0.62)
        rows = self.policy_pages[self.index]
        if not rows:
            self.mid(y + 35, "확인할 계약 정보가 없습니다.", 11, "K", slate)
        for i, ((row, lines), height) in enumerate(rows):
            status = payment_status(row)
            pay = {PAID: "납입 완료", ESTIMATED: "완납 추정", WAIVED: WAIVED, SINGLE: SINGLE}.get(
                status, _payment_year(row)
            )
            cnt = _clean(row.get("payment_count"))
            if cnt in ("", "-", UNKNOWN):
                cnt = "횟수 미확인"
            premium = _premium(row)
            color, code = {ACTIVE: ("#285A81", 0), PAID: (teal, 1), UNKNOWN: ("#995525", 2)}.get(
                status, ("#745F37", 3)
            )
            self.txt(L + 3, y + 22, _clean(row.get("company")) or UNKNOWN, 11.3, "B", ink, mw=182)
            for j, t in enumerate(lines):
                self.txt(L + 3, y + 40 + 14 * j, t, 10.15, "K", slate, t=-0.12, mw=185)
            self.rt(y + 30, premium if premium == UNKNOWN else premium + "원", 11.4, "K", ink, x=p + 54, mw=64)
            self.penny(q + 7, y + 22, status, color, code)
            self.txt(q + 2, y + 40, cnt, 10.3, "K", slate, mw=83)
            self.txt(s + 1, y + 22, pay, 10.75, "K", ink, mw=118)
            self.txt(
                s + 1, y + 40, _clean(row.get("coverage_period")) or UNKNOWN, 10.0, "K", slate, t=-0.14, mw=118
            )
            y += height
            self.hr(y, L, R, pale if i == len(rows) - 1 else rule, 0.52)
        # Preserve the full memo on a short table. Use its remaining space for
        # long product names before starting an extra sheet.
        if not self.index and y <= 645:
            shift = max(0, y - 586)
            self.section(624 + shift, "보험료 관리 메모")
            self.check(L + 3, 653 + shift, "갱신 시 보험료 변동 여부")
            self.check(L + 230, 653 + shift, "납입 완료 예정일과 계약 유지 상태")
            for yy in (687, 715):
                if yy + shift <= 715:
                    self.hr(yy + shift, L, R, rule, 0.40)
        self.footnote(
            741,
            "월 납입액은 납입 중인 계약만 합산했습니다. 완납, 완납 추정, 납입 면제, 일시납, 상태 미확인 계약은 제외했습니다.",
        )
        self.footnote(
            759, "납입 횟수와 종료 시점은 조회 자료로 추정한 값입니다. 실제 납입 내역은 보험사에서 확인해 주세요."
        )

    def coverage(self):
        self.title("COVERAGE", "나의 핵심 보장", "진단비와 실손의료비 등 주요 보장의 가입금액을 정리했습니다.")

        def amount(key):
            return self.values.get(key, ("", UNKNOWN, ()))[1]

        if not self.index:
            self.section(178, "3대 질병 진단비")
            self.hr(192, L, R, glint, 0.68)
            cw = (R - L) / 3
            for i, (icon, key) in enumerate(zip(("ribbon", "brain", "heart"), MAIN)):
                x = L + cw * (i + 0.5)
                self.pict(x, 236, icon, 1.06, True)
                self.mid(284, LABELS[key], 12.45, "B", ink, -0.17, x)
                value = amount(key)
                muted = value in ("없음", UNKNOWN)
                self.mid(
                    315,
                    value,
                    16 if muted else 20,
                    "K" if muted else "B",
                    slate if muted else ink,
                    -0.2,
                    x,
                    mw=cw - 15,
                )
                if i != 2:
                    self.line(x + cw / 2, 214, x + cw / 2, 320, pale, 0.50)
            companies = _companies(c for k in MEDICAL for c in self.values.get(k, ("", UNKNOWN, ()))[2])
            self.section(368, "실손의료비")
            self.rt(368, companies, 10.1, "K", slate, mw=300)
            self.hr(382, L, R, glint, 0.72)
            mx = (L + 67, L + 230, L + 400)
            for x, t in zip(mx, ("진료 구분", "질병", "상해")):
                self.mid(407, t, 11.25, "B", ink, 0, x)
            self.hr(420, L, R, pale, 0.58)
            for i, t in enumerate(("입원", "통원 (외래)")):
                y = 449 + i * 41
                self.mid(y - 2, t, 11.85, "K", ink, -0.25, mx[0])
                for j, x in enumerate(mx[1:]):
                    value = amount(MEDICAL[2 * j + i])
                    muted = value in ("없음", UNKNOWN)
                    self.mid(
                        y,
                        value,
                        12.5 if muted else 15,
                        "K" if muted else "B",
                        slate if muted else ink,
                        0,
                        x,
                        mw=144,
                    )
                self.hr(y + 12, L, R, rule if i == 0 else pale, 0.46 if i == 0 else 0.67)
            self.footnote(525, "질병과 상해를 한 담보로 보장하는 경우 같은 줄의 두 금액을 합산하지 않습니다.")
            self.footnote(542, "통원은 외래 진료 한도만 표시했습니다.")
        tight = not self.index and len(self.benefits[0]) == 3
        top = (586 if tight else 605) if not self.index else 189
        self.section(top - 14, "기타 보장")
        self.hr(top, L, R, glint, 0.68)
        self.txt(L + 4, top + 25, "보장 항목", 10.9, "B", ink)
        self.txt(L + 198, top + 25, "보험사", 10.9, "B", ink)
        self.rt(top + 25, "가입금액", 10.9, "B", ink, x=R - 5)
        self.hr(top + 38, L, R, pale, 0.54)
        rows = self.benefits[self.index]
        step = (31 if tight else 38) if not self.index else 35
        for i, (lbl, ins, amt) in enumerate(rows):
            y = top + 62 + step * i
            self.txt(L + 4, y, lbl, 11.8, "K", ink, mw=184)
            self.txt(L + 198, y, ins, 11.3, "K", slate, mw=150)
            self.rt(y, amt, 12.2, "B", ink, x=R - 5, mw=124)
            self.hr(y + 12, L, R, rule if i < len(rows) - 1 else pale, 0.48)
        if not rows:
            self.mid(top + 62, "추가로 표시할 보장 항목이 없습니다.", 11, "K", slate)
        if self.unmapped:
            self.footnote(740, f"분류되지 않은 담보 {self.unmapped}건은 보장분석 원문에서 확인해 주세요.")
        self.footnote(
            758,
            "‘없음’은 분석 자료에서 해당 보장의 가입금액이 0원인 경우입니다. 실제 지급액은 계약 조건에 따라 달라집니다.",
        )

    def review(self):
        self.title(
            "REVIEW PLANNER", "보험관리 계획 및 점검", "보험을 준비한 이유와 다음에 점검할 내용을 적어 두세요."
        )
        self.section(179, "함께 확인할 사항")
        self.hr(194, L, R, glint, 0.64)
        for i, s in enumerate(
            [
                "먼저 준비하고 싶은 보장",
                "매달 부담 없이 낼 수 있는 보험료",
                "가족 구성이나 직업의 변화",
                "더 확인할 계약과 보장 내용",
            ]
        ):
            self.check(L + 4 + 246 * (i % 2), 222 + 33 * (i // 2), s)
        self.hr(274, L, R, pale, 0.58)
        self.section(315, "이번 보험을 준비한 이유")
        self.pict(R - 12, 309, "pencil", 0.61)
        for i in range(4):
            self.hr(352 + i * 32, L, R, rule, 0.44)
        if self.design_note:
            for i, t in enumerate(self.wrap(self.design_note, R - L - 8, 10.5, 4)):
                self.txt(L + 3, 345 + i * 32, t, 10.5, "K", slate, mw=R - L - 8)
        self.section(494, "정기 점검 기록")
        self.pict(R - 12, 488, "calendar", 0.66)
        self.grid(510, [L + 87, L + 326], ["점검일", "함께 확인한 내용", "다음 점검일과 할 일"], 4, 33.7, 32)
        self.section(713, "추가 메모")
        self.hr(753, L, R, rule, 0.45)

    def claim_guide(self):
        self.title(
            "CLAIMS GUIDE", "보험금 청구 가이드", "진료를 받은 뒤부터 보험금을 받기까지, 순서대로 확인해 보세요."
        )
        steps = [
            ("medical", "진료 내역 확인", "진료 날짜와 치료 내용을 확인하고 영수증을 보관해 주세요."),
            ("inspect", "청구할 계약 확인", "가입한 보험 중 어떤 계약에 청구할 수 있는지 담당자와 확인하세요."),
            ("submit", "서류 준비와 접수", "보험사에서 안내한 서류를 준비해 공식 접수 창구로 제출하세요."),
            ("confirm", "처리 결과 확인", "접수번호를 적어 두고 추가 서류 요청과 지급 결과를 확인하세요."),
        ]
        for i, (ico, lab, sub) in enumerate(steps):
            y = 184 + i * 64
            x = L + 23
            self.pict(x, y, ico, 0.86, True)
            if i < 3:
                self.line(x, y + 23, x, y + 41, glint, 0.55)
                self.dia(x, y + 32, 1.98, gold, True, 0.80, 0.34)
            self.txt(L + 63, y + 5, f"{i + 1:02d}", 17, "D", clay, t=0.36)
            self.txt(L + 108, y - 2.5, lab, 13.45, "B", ink, t=-0.20)
            self.txt(L + 108, y + 16.8, sub, 10.95, "K", slate, t=-0.11, mw=R - L - 106)
        self.section(442, "상황별 청구 서류 예시", "")
        self.hr(457, L, R, glint, 0.68)
        for i, (kind, docs) in enumerate(
            [
                ("통원 및 약제비", "진료비 영수증, 진료비 세부내역서, 처방전 등"),
                ("입원", "입퇴원확인서, 진료비 영수증과 세부내역서 등"),
                ("수술", "수술명과 수술 날짜가 적힌 서류 등"),
                ("진단", "진단서와 진단의 근거가 되는 검사 결과지 등"),
                ("사고 및 상해", "사고 경위와 진료 내용을 확인할 수 있는 자료 등"),
            ]
        ):
            y = 457 + 35.5 * i
            self.txt(L + 5, y + 22.4, kind, 11.25, "B", ink, t=-0.17)
            self.line(L + 106, y + 10, L + 106, y + 25, pale, 0.54)
            self.txt(L + 124, y + 22.4, docs, 11.0, "K", slate, t=-0.07)
            self.hr(y + 35.5, L, R, rule if i < 4 else glint, 0.44 if i < 4 else 0.59)
        self.footnote(
            659, "보험사와 청구 사유에 따라 필요한 서류가 다릅니다. 발급 전에 해당 보험사에 확인해 주세요."
        )
        self.pict(L + 24, 722, "phone", 0.89, True)
        self.txt(L + 65, 715, "어떤 보험에 청구할지 고민되시나요?", 14.5, "M", ink, t=-0.18, sw=0.16)

        if "advisor" in self.locations:
            page = self.locations["advisor"]
            self.txt(L + 65, 740, f"{page}쪽에 있는 담당자 연락처로 문의해 주세요.", 11.15, "K", slate)
            self.link("advisor", L, 686, R - L, 69)
        else:
            self.txt(L + 65, 740, "담당자에게 문의해 주세요.  " + self.phone, 11.15, "K", slate, mw=R - L - 70)

    def claim_record(self):
        self.title(
            "CLAIM RECORD",
            "보험금 청구 및 수령 기록",
            "청구일과 지급 결과를 기록하면 아직 처리 중인 건을 쉽게 찾을 수 있습니다.",
        )
        self.txt(L + 2, 182, "고객명", 10.3, "B", slate)
        self.txt(L + 55, 182, (self.name + " 고객님") if self.name else "", 14.8, "M", ink, t=0.04, sw=0.1, mw=142)
        self.txt(L + 235, 182, "기록 기간", 10.3, "B", slate)
        self.mid(182, "~", 11.4, "K", slate, x=L + 395)
        self.hr(194, L, L + 198, gold, 0.54)
        self.hr(194, L + 235, L + 382, gold, 0.54)
        self.hr(194, L + 408, R, gold, 0.54)
        self.section(239, "청구 및 지급 내역")
        self.grid(
            256,
            [L + 71, L + 156, L + 290, L + 390],
            ["청구일", "보험사", "청구 사유", "수령액 (원)", "처리 상태 / 지급일"],
            7,
            43,
            37,
        )
        self.section(637, "추가 서류 및 처리 메모")
        self.pict(R - 12, 630, "pencil", 0.65)
        for v in (672, 705, 738):
            self.hr(v, L, R, rule, 0.45)
        self.footnote(762, "처리 중인 건은 현재 상태를 적고, 보험금을 받으면 지급일과 수령액을 기록해 주세요.")

    def advisor(self):

        self.mid(59, "YOUR INSURANCE ADVISOR", 9.8, "S", clay, 1.93)
        self.mid(105, "나의 보험 담당자", 29.7, "M", ink, -0.37, sw=0.31)
        self.mid(135, "보장을 점검하거나 보험금을 청구하실 때 편하게 연락해 주세요.", 11.1, "K", slate, -0.12)
        # Personal calling card with space for details to be handwritten.
        top, bottom = 168, 423
        for xx, sx in [(L, 1), (R, -1)]:
            for yy, sy in [(top, 1), (bottom, -1)]:
                self.line(xx, yy + sy * 11, xx, (top + bottom) / 2, glint, 0.56)
                self.line(xx + sx * 11, yy, X, yy, glint, 0.56)
                self.path(
                    [
                        (xx, yy + sy * 11),
                        (xx + sx * 6.2, yy + sy * 11, xx + sx * 11, yy + sy * 6.2, xx + sx * 11, yy),
                    ],
                    glint,
                    0.56,
                )
                self.gleam(xx + sx * 2.5, yy + sy * 2.5, 3.7, rich, 0.82)
        self.corner(R - 8, top + 7, 1, 1, 0.81)
        self.corner(L + 8, top + 7, -1, 1, 0.81)
        self.logo(self.theme, X, 210, 0.72)
        if self.staff:
            self.mid(275, self.staff, 26, "M", ink, 0.52, mw=325)
        else:
            self.hr(278, X - 92, X + 92, gold, 0.52)
        for i, (x, y, label) in enumerate(
            [
                (L + 29, 313, "소속"),
                (X + 17, 313, "연락처"),
                (L + 29, 368, "이메일 / 카카오톡"),
                (X + 17, 368, "상담 가능 시간"),
            ]
        ):
            self.txt(x, y, label, 10.5, "B", ink, t=-0.06)
            self.hr(y + 28, x, x + 201, rule, 0.48)
            if i < 2:
                self.txt(x, y + 22, (self.org, self.phone)[i], 11.75, "K", ink, mw=199)
        self.section(471, "이럴 때 함께 점검해요")
        self.hr(487, L, R, glint, 0.75)
        items = [
            ("주소나 연락처 변경", "보험 안내를 받으실 수 있도록 등록 정보를 확인합니다."),
            ("직업이나 운전 여부 변경", "보험사에 알려야 하는 내용이 있는지 살펴봅니다."),
            ("납입 계좌나 방법 변경", "변경 후 첫 보험료가 정상적으로 납부됐는지 확인합니다."),
            ("가족 구성이나 건강 변화", "달라진 상황에 맞게 필요한 보장을 함께 점검합니다."),
        ]
        for j, (a, b) in enumerate(items):
            y = 487 + 37.5 * j
            self.txt(L + 4, y + 23.2, a, 11.1, "B", ink, t=-0.20)
            self.txt(L + 155, y + 23.2, b, 10.65, "K", slate, t=-0.13, mw=R - L - 156)
            self.hr(y + 37.5, L, R, rule if j < 3 else glint, 0.44 if j < 3 else 0.57)
        self.footnote(662, "계약 후 알릴 의무와 변경 절차는 각 계약의 약관과 보험사 안내를 확인해 주세요.")
        self.short_ornament(X, 709, 118)
        self.mid(
            745,
            (self.name + " " if self.name else "") + "고객님, 믿고 맡겨 주셔서 감사합니다.",
            16.2,
            "M",
            ink,
            0.04,
            sw=0.11,
            mw=R - L - 16,
        )


def build_portfolio_pdf(
    parsed,
    profile=None,
    selected_sections=None,
    *,
    as_of=None,
    design_note="",
    handwritten=True,
    design=DEFAULT_DESIGN,
):
    """Generate inserts only. Keep the existing two-value API and printed order."""
    selected = set(SECTION_KEYS if selected_sections is None else selected_sections)
    if not selected or selected - set(SECTION_KEYS):
        raise ValueError("출력할 속지를 한 개 이상 선택해 주세요.")
    if parsed.get("common_only") and selected.intersection({"contracts", "coverage"}):
        raise ValueError("공통 속지에서는 계약 및 보장 내역을 선택할 수 없습니다.")
    stream = BytesIO()
    pdf = _Portfolio(
        _canvas(stream, design, "속지"),
        design,
        parsed,
        profile or {},
        selected,
        as_of or today_kst(),
        handwritten,
        design_note,
    )
    pdf.render()
    return stream.getvalue(), pdf.total


def build_print_set(
    parsed,
    profile,
    selected_sections,
    *,
    design=DEFAULT_DESIGN,
    width=35,
    length=250,
    as_of=None,
    handwritten=True,
):
    """Build everything from one selection. The exterior never receives a customer's record."""
    profile = profile or {}
    front = BytesIO()
    c = _canvas(front, design, "파일철 겉표지")
    SignatureArt(c, design).front(_staff(profile), _clean(profile.get("phone")))
    c.save()
    strip = BytesIO()
    c = _canvas(strip, design, "측면 라벨")
    SignatureArt(c, design).label(width, length)
    c.save()
    files = {"front": front.getvalue(), "spine": strip.getvalue()}
    pages = 0
    if selected_sections is None or selected_sections:
        files["inserts"], pages = build_portfolio_pdf(
            parsed, profile, selected_sections, as_of=as_of, handwritten=handwritten, design=design
        )
    # Clone the linked inserts first. Inserting the front sheet leaves every
    # internal destination attached to its original page object.
    from pypdf import PdfReader, PdfWriter

    if pages:
        writer = PdfWriter(clone_from=BytesIO(files["inserts"]))
    else:
        writer = PdfWriter()
    writer.insert_page(PdfReader(BytesIO(files["front"])).pages[0], index=0)
    writer.add_page(PdfReader(BytesIO(files["spine"])).pages[0])
    if not pages:
        writer.create_viewer_preferences()
        writer.viewer_preferences.print_scaling = "/None"
    writer.add_metadata(
        {"/Title": "나의 보험관리 포트폴리오", "/Subject": "VIP Signature Edition · " + DESIGNS[design]}
    )
    out = BytesIO()
    writer.write(out)
    files["all"] = out.getvalue()
    return files, pages
