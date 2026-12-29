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
