"""Customer-facing KB report. Raw contract indices are the identity throughout."""

from io import BytesIO
from pathlib import Path
from math import ceil
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.textsplit import wordSplit
from reportlab.graphics.shapes import Drawing, Rect
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Table,
    TableStyle,
    PageBreak,
    Spacer,
)
from modules.shared.report_fonts import coverage_fonts
from modules.consultation.coverage_logos import draw_logo, inline_logo
from modules.consultation.analyzer_pdf import amount, norm
from modules.consultation.coverage_payments import (
    ACTIVE, PAID, ESTIMATED, UNKNOWN, WAIVED, SINGLE, OTHER, FUTURE,
    monthly_summary, payment_status,
)

NAVY = "#17233C"
GOLD = "#B89555"
IVORY = "#F3EBDD"
LINE = "#E3E6EA"
STATUS_INK = {PAID: "#126449", ESTIMATED: "#217459", UNKNOWN: "#A35116", WAIVED: "#126449"}
ESTIMATE_NOTE = "납입횟수와 금액은 현재 보험료와 납입기간을 기준으로 추정하며, 실제 납입 내역과 다를 수 있습니다."


def _payment_fields(payment):
    def amount_text(key):
        return "산출 불가" if payment["payment_unknown"] else f"{payment[key]:,}원"
    return [("납입횟수", payment["payment_count"] if not payment["payment_unknown"] else "산출 불가"),
            ("총보험료", amount_text("total")), ("납입완료", amount_text("paid")),
            ("납입예정", amount_text("remaining"))]


def _progress(payment, width, ink):
    paid, total = payment["paid_count"], payment["total_count"]
    ratio = paid / total
    bar = Drawing(width, 6)
    bar.add(Rect(0, 1, width, 4, rx=2, ry=2, fillColor=colors.HexColor("#DDE2E6"), strokeColor=None))
    if paid:
        bar.add(Rect(0, 1, width * ratio, 4, rx=2, ry=2, fillColor=colors.HexColor(ink), strokeColor=None))
    years, months = divmod(total - paid, 12)
    duration = " ".join(x for x in (f"{years}년" if years else "", f"{months}개월" if months else "") if x)
    remaining = f"남은 기간 {duration}" if duration else "잔여 0회"
    percent = f"{ratio * 100:.1f}".removesuffix(".0")
    return bar, f"납입 진행률  {percent}%     ·     {remaining}"


def ribbon(canvas, x, y, width, height):
    """Layer sweeping brand ribbons inside a bounded illustration area."""
    canvas.saveState()
    canvas.translate(x, y)
    canvas.scale(width, height)
    for offset, shade in [(0.34, "#344360"), (0.21, "#526079"), (0.12, GOLD), (0.10, "#283650")]:
        path = canvas.beginPath()
        path.moveTo(0, 0)
        path.curveTo(0.38, offset, 0.58, 0.0, 1, 0.65 + offset)
        path.lineTo(1, 0)
        path.close()
        canvas.setFillColor(colors.HexColor(shade))
        canvas.drawPath(path, fill=1, stroke=0)
    canvas.restoreState()


INSURERS = (
    ('한화생명', 'hanwha_life'),
    ('미래에셋생명', 'miraeasset_life'),
    ('신한라이프', 'shinhan_life'),
    ('흥국생명', 'heungkuk_life'),
    ('교보생명', 'kyobo_life'),
    ('메트라이프', 'metlife'),
    ('DB생명', 'db_life'),
    ('농협생명', 'nh_life'),
    ('라이나생명', 'lina_life'),
    ('KB라이프생명', 'kb_life'),
    ('삼성생명', 'samsung_life'),
    ('IBK연금보험', 'ibk_pension'),
    ('동양생명', 'tongyang_life'),
    ('ABL생명', 'abl_life'),
    ('KDB생명', 'kdb_life'),
    ('BNP파리바 카디프생명', 'bnp_cardif_life'),
    ('KB손해보험', 'kb_insurance'),
    ('한화손해보험', 'hanwha_general'),
    ('롯데손해보험', 'lotte_insurance'),
    ('라이나손해보험', 'lina_general'),
    ('삼성화재', 'samsung_fire'),
    ('하나손해보험', 'hana_insurance'),
    ('예별손해보험', 'yebyeol'),
    ('흥국화재', 'heungkuk_fire'),
    ('DB손해보험', 'db_insurance'),
    ('메리츠화재', 'meritz_fire'),
    ('현대해상', 'hyundai_marine'),
    ('AIG손해보험', 'aig_insurance'),
)


def money(value):
    return f"{value:,.6f}".rstrip("0").rstrip(".")


def components(contract, name, source):
    keys = (
        ("도수", "주사", "MRI")
        if "비급여실손" in name
        else ("간병인", "간병통합서비스")
    )
    buckets = [[], [], []] if len(keys) == 3 else [[], []]
    for row in contract["rows"]:
        standard = norm(row["standard"])
        if len(keys) == 2 and ("상해" if "상해" in name else "질병") not in standard:
            continue
        if len(keys) == 3 and (row["kind"] != "실손" or "비급여" not in standard):
            continue
        for index, key in enumerate(keys):
            if key in standard:
                buckets[index].append(row["value"])
                break
    if not all(buckets):
        return None
    parts = [sum(bucket) for bucket in buckets]
    return parts if abs(sum(parts) - amount(source)) < 0.00001 else None


CONTRACT_LOGOS = {
    **dict(INSURERS),
    "한화생명보험": "hanwha_life",
    "DB손보": "db_insurance", "KB손보": "kb_insurance", "KB라이프생명보험": "kb_life",
    "하나손보": "hana_insurance", "신한라이프생명": "shinhan_life", "한화손보": "hanwha_general",
    "NH농협생명": "nh_life", "롯데손보": "lotte_insurance", "메트라이프생명": "metlife",
    "AIG손보": "aig_insurance", "라이나(에이스)손보": "lina_general",
    "AXA손보": "axa", "AXA손해보험": "axa", "AIA생명": "aia", "새마을금고중앙회": "mgcc",
    "푸본현대생명": "fubon", "NH농협손보": "nh_nonlife", "NH농협손해보험": "nh_nonlife",
    # Korea Post's 우정제비 CI, bundled from /site/kpost/images/bg/cymbol_mark.png
    # https://www.koreapost.go.kr/kpost/subIndex/4263.do
    "우정사업본부": "epost", "우체국보험": "epost", "우체국": "epost",
    "예별손보(구MG손보)": "yebyeol", "처브라이프생명": "chubb_life",
}


def insurer(index, company):
    symbol = inline_logo(CONTRACT_LOGOS.get(company))
    return f"{index:02}&#160;&#160;{symbol}{escape(company)}"


def build_signature(parsed, profile, selected_labels=None):
    from modules.consultation.analyzer_exports import selected_coverage_rows

    from modules.consultation.analyzer_state import sort_contracts
    from modules.consultation.analyzer_limits import DEFAULT_LIMITS
    parsed = sort_contracts(parsed)
    limits = parsed.get("comparison_limits", DEFAULT_LIMITS)
    raw = parsed["kb"]
    comparison = [row for row in selected_coverage_rows(parsed, selected_labels)
                  if row["label"] != "일반사망"]
    contracts = raw["contracts"]
    body_font, font = coverage_fonts()
    out = BytesIO()
    doc = SimpleDocTemplate(
        out,
        pagesize=A4,
        leftMargin=21,
        rightMargin=21,
        topMargin=49,
        bottomMargin=37,
        title="화랑 보장분석",
    )
    story = []

    def para(text, size=9, color=NAVY, face=None, leading=None):
        style = ParagraphStyle(
            "cell",
            fontName=face or body_font,
            fontSize=size,
            leading=leading or size * 1.45,
            textColor=colors.HexColor(color),
            wordWrap="CJK",
        )
        import unicodedata

        return Paragraph(
            escape(unicodedata.normalize("NFKC", str(text))).replace("\n", "<br/>"),
            style,
        )

    def record_section(flowable):
        entry = getattr(flowable, "outline", None)
        if entry:
            key, title = entry
            doc.canv.bookmarkPage(key)
            doc.canv.addOutlineEntry(title, key)

    doc.afterFlowable = record_section

    def heading(text):
        title = para(text, 19, face=font)
        title.outline = (f"section{len(story)}", text)
        story.extend([title, Spacer(1, 12)])

    def table(headers, rows, widths, size=10, repeat_title=None, column_rules=False):
        data = [
            [
                para(s, size, "#FFFFFF", font) if not isinstance(s, Paragraph) else s
                for s in headers
            ]
        ]
        data.extend(
            [
                [v if isinstance(v, Paragraph) else para(v, size) for v in row]
                for row in rows
            ]
        )
        repeat = 1
        style = [("BACKGROUND", (0, 0), (-1, 0), NAVY)]
        if column_rules:
            for column in range(1, len(headers)):
                thickness = 0.9 if column == 2 else 0.55
                style.append(("LINEBEFORE", (column, 0), (column, -1), thickness, colors.HexColor("#A7B2C2")))
        if repeat_title:
            for row in data:
                row[-1].style.alignment = 2
            company, product, terms, payment = repeat_title
            status = payment_status(payment)
            ink = STATUS_INK.get(status, "#345678")
            full = [""] * (len(headers) - 1)
            field_width = (doc.width - 22) / 3
            fields = Table(
                [[para(f"{label}　{value}", 10) for label, value in terms]],
                colWidths=[field_width] * 3,
                style=[("VALIGN", (0, 0), (-1, -1), "TOP"),
                       ("TOPPADDING", (0, 0), (-1, -1), 0),
                       ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                       ("LEFTPADDING", (0, 0), (-1, -1), 3),
                       ("RIGHTPADDING", (0, 0), (-1, -1), 9)],
            )
            inner_width = doc.width - 22
            details = _payment_fields(payment)
            breakdown = Table(
                [[para(label, 8.5, "#526076") for label, _ in details],
                 [para(value, 11, NAVY, font) for _, value in details]],
                colWidths=[inner_width / 4] * 4,
                style=[("LINEABOVE", (0, 0), (-1, 0), .5, "#DCD9D1"),
                       ("TOPPADDING", (0, 0), (-1, 0), 6),
                       ("TOPPADDING", (0, 1), (-1, 1), 0),
                       ("BOTTOMPADDING", (0, 0), (-1, 0), 0),
                       ("LEFTPADDING", (0, 0), (-1, -1), 3)])
            body = [fields, Spacer(1, 7), breakdown]
            if not payment["payment_unknown"]:
                bar, progress = _progress(payment, inner_width - 202, ink)
                body.append(Table([[para(progress, 9, ink, font), bar]], colWidths=[191, inner_width - 191],
                                  style=[("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                                         ("LEFTPADDING", (0, 0), (-1, -1), 3)]))
            body.extend([Spacer(1, 4), para(f"{parsed['calculation_month']} 기준   ·   {ESTIMATE_NOTE}", 8, "#526076")])
            data[:0] = [
                [[para(company + "     ·     " + status, 9.5, ink, font), Spacer(1, 3), para(product, 14, NAVY, font)]] + full,
                [body] + full,
                [Spacer(1, 9)] + full,
            ]
            repeat = 4
            style.extend([
                ("SPAN", (0, 0), (-1, 0)), ("SPAN", (0, 1), (-1, 1)),
                ("BACKGROUND", (0, 0), (-1, 1), "#F6F3EC"),
                ("SPAN", (0, 2), (-1, 2)), ("BACKGROUND", (0, 3), (-1, 3), NAVY),
                ("LINEBEFORE", (0, 0), (0, 1), 1.25, GOLD),
            ])
        grid = Table(data, colWidths=[w * (doc.width - 12) / sum(widths) for w in widths], repeatRows=repeat, hAlign="LEFT")
        grid.setStyle(
            TableStyle(
                style
                + [
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    (
                        "ROWBACKGROUNDS",
                        (0, repeat),
                        (-1, -1),
                        [colors.white] if repeat_title else [colors.white, colors.HexColor("#F7F6F2")],
                    ),
                    ("LINEBELOW", (0, repeat), (-1, -1), 0.35, colors.HexColor(LINE)),
                    ("TOPPADDING", (0, 0), (-1, -1), 1.5 if size < 8 else 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5 if size < 8 else 3),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(grid)

    assets = Path(__file__).resolve().parents[2] / "assets"

    def watermark(canvas, right):
        canvas.saveState()
        canvas.setFillAlpha(0.62)
        mark = "화랑 WORKSPACE"
        mark_x = right - canvas.stringWidth(mark, font, 8)
        canvas.drawImage(str(assets.parent / "static" / "workspace-icon-180.png"),
                         mark_x - 15, 13, 11, 11, mask="auto")
        canvas.setFillColor(colors.HexColor("#556176"))
        canvas.setFont(font, 8)
        canvas.drawString(mark_x, 15, mark)
        canvas.restoreState()

    def cover(canvas, document):
        canvas.saveState()
        canvas.setFillColor(colors.HexColor("#F9F6EF"))
        width, height = document.pagesize
        bleed = 3
        canvas.rect(-bleed, 240, width + 2 * bleed, height - 240 + bleed, fill=1, stroke=0)
        for index, shade in enumerate(("#DAE2E6", "#C6D2DA", GOLD, "#EAE4D8")):
            path = canvas.beginPath()
            path.moveTo(-bleed, 240)
            path.curveTo(214, 290, 405, 255, width + bleed, 445 - index * 17)
            path.lineTo(width + bleed, 240)
            path.close()
            canvas.setFillColor(colors.HexColor(shade))
            canvas.drawPath(path, fill=1, stroke=0)
        # The bundled brand mark is RGB with a white matte, not an alpha PNG.
        # Use a PDF colour-key mask, including white counters inside the letters.
        canvas.drawImage(str(assets / "hanwha_life_lab.png"), 39, 770, 139, 39,
                         preserveAspectRatio=True, mask=[248, 255, 248, 255, 248, 255])
        canvas.setFillColor(colors.HexColor("#576577"))
        canvas.setFont(font, 23)
        canvas.drawString(40, 550, raw["customer_name"] + " 님의")
        canvas.setFillColor(colors.HexColor(NAVY))
        canvas.setFont(font, 52)
        canvas.drawString(40, 475, "보장분석")
        canvas.setFillColor(colors.HexColor(NAVY))
        for x, label, value in [(40, "조회 기준일", raw["source_date"]), (212, "가입 계약", f"{len(contracts)}건")]:
            canvas.setFillColor(colors.HexColor("#F5F5F2"))
            canvas.roundRect(x, 184, 158, 44, 4, fill=1, stroke=0)
            canvas.setFillColor(colors.HexColor(NAVY))
            canvas.setFont(body_font, 9)
            canvas.drawString(x + 12, 213, label)
            canvas.setFont(font, 14)
            canvas.drawString(x + 12, 191, value)
        staff = " ".join(" ".join(str(profile.get(k) or "").split())
                         for k in ("display_name", "position_name")).strip()
        watermark(canvas, 555)
        if staff:
            label = "담당자   " + staff
            size = 11
            while size > 8 and canvas.stringWidth(label, font, size) > 170:
                size -= .5
            canvas.setFont(font, size)
            lines = wordSplit(label, 170, font, size)
            for i, (_, line) in enumerate(lines):
                canvas.drawRightString(552, 191 + 12 * (len(lines) - i - 1), line)
        canvas.setStrokeColor(colors.HexColor(LINE))
        canvas.line(40, 171, 555, 171)
        canvas.setFont(font, 10)
        canvas.drawString(40, 152, "취급 보험사")
        for index, (name, key) in enumerate(sorted(INSURERS, key=lambda item: len(item[0].replace(" ", "")))):
            row, col = divmod(index, 6)
            x, y = 40 + col * 87, 129 - row * 23
            has_logo = draw_logo(canvas, key, x, y - 2, 12, 12)
            canvas.setFont(body_font, 7.5)
            canvas.drawString(x + (15 if has_logo else 0), y, name)
        canvas.restoreState()

    def footer(canvas, document):
        canvas.setFont(font, 9)
        canvas.setFillColor(colors.HexColor(NAVY))
        canvas.drawString(29, 811, "HWARANG")
        ribbon(canvas, 88, 811, 38, 9)
        canvas.drawRightString(565, 811, "화랑 보장분석   /   " + raw["source_date"])
        watermark(canvas, 535)
        canvas.drawRightString(565, 15, str(document.page))

    story.append(PageBreak())
    heading(raw["customer_name"] + " 님의 계약 현황")
    payment_rows = parsed["contracts"]
    known = [r for r in payment_rows if not r["payment_unknown"]]
    monthly, statuses = monthly_summary(payment_rows)
    life = sum(any(word in c["company"] for word in ("생명", "라이프", "연금보험")) for c in contracts)
    nonlife = sum(any(word in c["company"] for word in ("손해", "손보", "화재", "해상", "보증보험")) for c in contracts)
    counts = f"생보 {life}건 · 손보 {nonlife}건"
    other = len(contracts) - life - nonlife
    if other:
        counts += f" · 기타 {other}건"

    def subtotal(values):
        if not values:
            return "산출 불가"
        return f"{sum(values):,}원"

    metrics = [("유지 계약", counts), ("현재 납입 월 보험료", monthly),
               ("납입완료 추정", subtotal([r["paid"] for r in known])),
               ("납입예정 추정", subtotal([r["remaining"] for r in known]))]
    width = doc.width - 12
    summary = Table([[para(k,8.4,"#526076",body_font) for k,v in metrics],[para(v,12,NAVY,font) for k,v in metrics]],colWidths=[width*f for f in (.22,.25,.25,.28)],hAlign="LEFT",style=[("BACKGROUND",(0,0),(-1,-1),"#F5F5F2"),("LEFTPADDING",(0,0),(-1,-1),8),("TOPPADDING",(0,0),(-1,0),6),("BOTTOMPADDING",(0,0),(-1,0),0),("BOTTOMPADDING",(0,1),(-1,1),6)])
    parts = [f"유지 계약 {len(contracts)}건"]
    parts.extend(f"{s} {statuses[s]}건" for s in (ACTIVE, PAID, ESTIMATED, WAIVED, SINGLE, OTHER, FUTURE, UNKNOWN) if statuses[s])
    story.extend([summary, Spacer(1, 8), para("   ·   ".join(parts), 9.5, NAVY, font),
                  para(f"{parsed['calculation_month']} 기준   ·   {ESTIMATE_NOTE}", 8, "#526076"), Spacer(1, 7)])
    for index, (c, payment) in enumerate(zip(contracts, payment_rows), 1):
        premium = "미제공" if c["premium_missing"] else f"{c['monthly']:,}원"
        start_year, start_month = map(int, c["start"][:7].split("-"))
        last_month = start_year * 12 + start_month - 1 + c["years"] * 12 - 1
        pay_end = f"{last_month // 12}.{last_month % 12 + 1:02}" if c["years"] > 0 and c["cycle"] == "월납" else "미제공"
        maturity = "종신" if c["end"].startswith("9999") else c["end"][:7].replace("-", ".") + " · " + c["maturity"]
        status = payment_status(payment)
        ink = STATUS_INK.get(status, "#36597A")
        holder = (c.get("holder") or "").strip() or "미제공"
        insured = (c.get("insured") or "").strip() or "미제공"
        info = [
            ("계약자", holder), ("주피보험자", insured),
            ("계약년월", c["start"][:7].replace("-", ".")), ("납입만기(예정)", pay_end), ("보장만기", maturity),
            ("납입주기", c["cycle"]), *_payment_fields(payment),
        ]
        premium_label = para(premium, 10.5, ink, font)
        premium_label.style.alignment = 2
        status_label = para(status, 9, ink, font)
        status_label.style.alignment = 2
        shade = "#EBF5F0" if status in (PAID, ESTIMATED) else "#F0F3F5"
        title = Table([[Paragraph(insurer(index,c["company"]),ParagraphStyle("insurer",fontName=font,fontSize=9.5,leading=12,textColor=colors.HexColor(NAVY))), para(c["product"], 10, NAVY, font, leading=12), status_label, premium_label]],
                      colWidths=[119, width-263, 60, 84], style=[("VALIGN",(0,0),(-1,-1),"MIDDLE"),("BACKGROUND",(0,0),(-1,-1),shade)])
        inline_style = ParagraphStyle("contract field", fontName=font, fontSize=9,
                                      leading=13, textColor=colors.HexColor(NAVY), wordWrap="CJK")
        # ReportLab’s CJK splitter expects text in every fragment, including inline images.
        marked_style = ParagraphStyle("marked contract party", parent=inline_style, wordWrap=None)
        def field(label, value):
            mark = ""
            if holder != insured and label in ("계약자", "주피보험자"):
                icon = assets / "contract_party_star.png"
                mark = f'&#160;<img src="{icon}" width="8" height="8" valign="middle"/>'
            return Paragraph(f'<font name="{body_font}" size="7.2" color="#48566B">{escape(label)}</font>'
                             f'&#160;&#160;{escape(str(value))}{mark}', marked_style if mark else inline_style)
        fields = [[field(k, v) for k, v in info[offset:offset+5]] for offset in (0, 5)]
        card = Table([[title, "", "", "", ""]] + fields,
                     colWidths=[width*f for f in (.145,.196,.21,.21,.239)], splitByRow=0, hAlign="LEFT",
                     style=[("SPAN",(0,0),(-1,0)),("VALIGN",(0,0),(-1,-1),"MIDDLE"),
                            ("LEFTPADDING",(0,0),(0,0),0),("RIGHTPADDING",(0,0),(0,0),0),
                            ("LEFTPADDING",(0,1),(-1,-1),3),("RIGHTPADDING",(0,1),(-1,-1),2),
                            ("TOPPADDING",(0,0),(-1,-1),3),("BOTTOMPADDING",(0,0),(-1,-1),3),
                            ("LINEBELOW",(0,2),(-1,2),0.25,"#E4E8EB")])
        story.append(card)
        if index < len(contracts):
            story.append(Spacer(1, 16))
    from modules.consultation.coverage_overview import add_overview
    add_overview(story, comparison, limits, heading, para, doc.width - 12, doc.height - 12)
    for i, c in enumerate(contracts):
        story.append(PageBreak())
        story.append(
            Paragraph(
                f'<a name="contract{i}"/>계약별 상세 내역',
                ParagraphStyle("detail", fontName=font, fontSize=19, leading=27),
            )
        )
        story[-1].outline = (
            f"detail{i}",
            f"{c['company']} · {c['product']} · {c['start']}",
        )
        story.append(Spacer(1, 15))
        premium = "미제공" if c["premium_missing"] else f"{c['monthly']:,}원"
        premium_label = "월 보험료" if c["cycle"] == "월납" else f"{c['cycle']} 보험료"
        title = (f"{c['company']}  ·  계약 {i + 1:02}", c["product"],
                 (("가입일", c["start"]), ("만기", c["maturity"]), (premium_label, premium)), payment_rows[i])
        table(
            ["담보 분류", "회사 담보명", "가입금액"],
            [[para(r["standard"], 10, "#455268"), r["raw"], money(r["value"]) + "만원"] for r in c["rows"]],
            [120, 327, 84],
            10.5,
            title,
        )
    if raw["history"]:
        story.append(PageBreak())
        heading("실효·해지 계약 현황")
        table(
            ["상태", "보험사", "상품명", "가입일", "주기", "납입", "만기", "보험료"],
            raw["history"],
            [32, 52, 192, 68, 39, 38, 41, 69],
            10,
        )
    groups = ceil(len(contracts) / 5)
    for group in range(groups):
        first = group * len(contracts) // groups
        subset = contracts[first : (group + 1) * len(contracts) // groups]
        headers = ["보장 항목 (만원)", "전체"]
        for i, c in enumerate(subset, first):
            text = (
                escape(c["company"] + " · " + c["product"])
                + "<br/>"
                + escape(c["start"])
            )
            headers.append(
                Paragraph(
                    f'<link href="#contract{i}" color="white">{text}</link>',
                    ParagraphStyle(
                        "link", fontName=font, fontSize=10, leading=13, wordWrap="CJK"
                    ),
                )
            )
        rows = []
        for item in comparison:
            values = item["values"]
            total = money(sum(values)) if all(isinstance(v, (int, float)) for v in values) else "확인 필요"
            cells = []
            for value in values[first:first + len(subset)]:
                if isinstance(value, str):
                    cells.append(value)
                else:
                    cells.append(money(value) if value else "–")
            rows.append([item["display"], total, *cells])
        story.append(PageBreak())
        heading("상품별 보장 비교")
        table(headers, rows, [114, 73] + [344 / len(subset)] * len(subset), 10, column_rules=True)
    doc.build(story, onFirstPage=cover, onLaterPages=footer)
    return out.getvalue()
