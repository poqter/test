"""Synthetic product schedules for offline and browser tests."""
from pathlib import Path

import openpyxl
from PIL import Image, ImageDraw, ImageFont
from reportlab.pdfgen.canvas import Canvas


def samples(folder):
    folder = Path(folder)
    book = openpyxl.Workbook()
    ws = book.active
    ws.title = "상품 원문"
    ws.append(["보험사", "상품명", "특약명", "가입금액(만원)", "월보험료(원)", "납입기간", "보장기간", "갱신 여부", "지급조건"])
    companies = ["가람손보", "새봄생명", "온누리생명"]
    for j, title in enumerate(["암진단비", "유사암 진단", "뇌혈관질환 진단", "허혈성심장질환 진단",
                              "항암방사선치료", "항암약물치료", "질병수술비", "깁스치료"]):
        for i, company in enumerate(companies):
            price = [[30600, 9100, 23120], [2100, 1200, 2550], [8620, 9470, 10100], [4600, 3870, 7000],
                     [4210, 5050, 3710], [5240, 3950, 3610], [4700, 5250, 4320], [2530, 1200, 1910]][j][i]
            amount = [3000, 1000, 2000][i] if not j else [0, 200, 1000, 1000, 1000, 1000, 20, 20][j]
            ws.append([company, "가상 건강 플랜 " + "ABC"[i] + " (v2.1)", title, amount, price,
                       "20년납" if i != 1 else "10년납", "종신" if i == 2 else "100세",
                       ["비갱신", "10년 갱신", None][i], ["최초 1회", "연간 1회", "약관 확인"][i]])
    extra = book.create_sheet("추가 자료")
    extra.append([c.value for c in ws[1]])
    for title, amount, premium in [("신규 로봇재활치료 Z-9", 100, 0), ("임의 담보", None, "미가입"),
                                   ("미기재 특약", 0, None), ("불명 특약", "??", "??")]:
        extra.append([companies[0], "가상 건강 플랜 A (v2.1)", title, amount, premium, "20년납", "90세"])
    book.save(folder / "sample.xlsx")
    variants = openpyxl.Workbook()
    variants.active.append([c.value for c in ws[1]] + ["질병코드", "지급횟수", "면책기간"])
    for company, product, name, condition in [
        (companies[0], "A v2", "신규 로봇재활치료 Z-9", "매회"),
        (companies[0], "A v3", "신규 로봇재활치료 Z-9", "매회"),
        (companies[0], "A v2", "신규 로봇재활치료 Z-9", "최초"),
        (companies[1], "A v2", "신규 로봇재활치료 Z-9", "매회"),
        (companies[0], "A v2", "뇌혈관질환진단비", "최초"),
        (companies[1], "A v2", "뇌혈관질환진단특약", "매회"),
        (companies[0], "A v3", "유사암진단비", "최초"),
        (companies[2], "C v1", "소액암진단비", "최초"),
        (companies[2], "C v1", "뇌출혈진단비", "최초"),
    ]:
        variants.active.append([company, product, name, 1000, 111, "10년납", "종신", "비갱신",
                                condition, "가상-코드", "연간 2회", "90일"])
    variants.save(folder / "variants.xlsx")
    pdf = Canvas(str(folder / "sample.pdf"), pagesize=(850, 520))
    for n in (1, 2):
        pdf.setFont("Helvetica", 15)
        pdf.drawString(30, 460, "INSURER: SampleCo")
        pdf.drawString(30, 430, "PRODUCT: Test-Plan (v1.3)")
        for x, head, val in [(30, "NAME", "Example" + str(n)), (260, "AMOUNTKRW", "5000000"),
                             (510, "MONTHLY", str(1300 + n)), (720, "PAY", "20Y")]:
            pdf.drawString(x, 340, head)
            pdf.drawString(x, 285, val)
        pdf.showPage()
    pdf.save()
    img = Image.new("RGB", (1500, 350), "white")
    pen = ImageDraw.Draw(img)
    font = ImageFont.truetype(str(Path(__file__).resolve().parents[1] / "assets/fonts/NotoSansKR-Regular.ttf"), 44)
    for x, head, val in [(45, "담보명", "골절진단비"), (520, "가입금액(만원)", "200"), (1100, "월보험료", "2500")]:
        pen.text((x, 50), head, fill="black", font=font)
        pen.text((x, 190), val, fill="black", font=font)
    img.save(folder / "sample.png")


def proposal(folder, name="proposal.pdf", pages=None):
    """Native attachment with a cover, continuing rider table and policy notes."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.pagesizes import A4

    folder = Path(folder)
    font = Path(__file__).resolve().parents[1] / "assets/fonts/NotoSansKR-Regular.ttf"
    pdfmetrics.registerFont(TTFont("ProposalKR", str(font)))
    c = Canvas(str(folder / name), pagesize=A4, invariant=1)

    def line(x, y, value, size=11):
        c.setFont("ProposalKR", size)
        c.drawString(x, y, value)

    for i, kind in enumerate(pages or ["cover", "info", "table", "continuation"] + ["info"] * 6):
        if kind in ("table", "continuation"):
            line(40, 775, "보험사: 가상손보")
            line(40, 750, "상품명: 가상건강보험 (v2.1)")
            xs = (40, 203, 328, 414, 500)
            if kind == "table":
                for x, label in zip(xs, ["특약명", "가입금액(만원)", "월보험료(원)", "납입기간", "보장기간"]):
                    line(x, 715, label)
            for j, title in enumerate(["암진단비", "뇌출혈진단비", "질병수술비", "유사암진단비", "골절진단비"]):
                for x, value in zip(xs, [title, "1000", str((i+1)*1000+j), "10년납", "90세"]):
                    line(x, 686-j*25, value)
        elif kind in ("scan", "mixed"):
            if kind == "mixed":
                line(40, 799, "가입 시 유의사항")
                line(40, 760, "계약 전 설명을 듣고 자세한 내용은 상품설명서와 약관을 확인해 주세요.")
                line(40, 730, "해약환급금은 이미 납입한 보험료보다 적거나 없을 수 있습니다.")
            c.drawImage(str(folder / "sample.png"), 26, 350, 540, 126)
        elif kind == "cover":
            line(46, 755, "보험 가입제안서", 20)
            line(46, 675, "보험사: 가상손보")
            line(46, 637, "상품명: 가상건강보험 (v2.1)")
            line(46, 551, "상품설명서와 약관을 확인하신 후 계약을 결정해 주세요.")
        elif kind == "info":
            line(46, 755, "가입 시 유의사항", 20)
            for j, value in enumerate([
                "이 자료는 고객님의 이해를 돕기 위한 안내입니다.",
                "계약 전 상품설명서와 약관을 확인하신 후 계약을 결정해 주세요.",
                "청약철회 및 계약 취소에 대한 세부 사항은 약관을 참고하세요.",
                "해약환급금은 납입한 보험료보다 적거나 없을 수 있습니다.",
                "보험계약자 및 피보험자는 계약 전 알릴 의무를 지켜야 합니다.",
            ]):
                line(40, 715-j*38, value)
        c.showPage()
    c.save()


def carrier_pages(folder, index, start, count):
    """A fictional issuer, example table, repeated beneficiary cells and detail pages."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.pagesizes import A4

    path = Path(folder) / f"sample-person-{index}.pdf"
    font = Path(__file__).resolve().parents[1] / "assets/fonts/NotoSansKR-Regular.ttf"
    pdfmetrics.registerFont(TTFont("LocalKR", str(font)))
    c = Canvas(str(path), pagesize=A4, invariant=1)

    def write(y, entries):
        c.setFont("LocalKR", 9)
        for x, word in entries:
            c.drawString(x + index, y, word)

    for n in range(1, start + (count-1)//30 + 4):
        write(790, [(28, f"보험사: 가상{index}손보")])
        write(770, [(28, f"상품명: 지역 건강보험 V{index}")])
        if n == 1:
            write(740, [(30, "보험료 예시")])
            write(700, [(30, "담보명"), (275, "가입금액"), (440, "월보험료")])
            write(679, [(30, "가상예시특약"), (275, "900만원"), (440, "15,000")])
        elif 0 <= (n-start)*30 < count:
            if n == start or n == start+2:
                write(740, [(30, "가입담보"), (210, "피보험자"), (275, "가입금액"),
                            (390, "월보험료"), (480, "납기/만기")])
            for ix in range((n-start)*30, min(count, (n-start+1)*30)):
                y = 710 - ix % 30 * 21
                write(y, [(30, f"신규 재활치료 {ix}"), (210, "가상인"), (275, "1천5백만원"),
                          (390, str(index*100+ix)), (480, "20년/90세")])
            if (n-start+1)*30 >= count:
                write(y-21, [(30, "보장보험료 합계"), (390, str(index*100*count+count*(count-1)//2))])
        else:
            write(710, [(30, "가입 시 유의사항")])
            write(670, [(30, "약관의 지급 조건과 면책 기간을 확인하세요.")])
            write(640, [(30, "계약자 가상인"), (275, "50만원"), (390, "12345")])
        c.showPage()
    c.save()
    return path
