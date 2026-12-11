"""Generate only fictional receipt/test markers for browser smoke checks."""
import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas

parser = argparse.ArgumentParser()
parser.add_argument("destination", type=Path)
parser.add_argument("--font", default="/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
args = parser.parse_args()
args.destination.mkdir(parents=True, exist_ok=True)

lines = [
    "진료비 영수증 / SYNTHETIC-SILSON-PAYLOAD-A81", "진료 구분: 통원", "기관종별: 의원",
    "급여 본인부담금 15,000", "공단부담금 25,000", "급여 전액본인부담금 0", "비급여 4,100",
]
pdfmetrics.registerFont(UnicodeCIDFont("HYSMyeongJo-Medium"))


def text_pdf(name, rows):
    c = canvas.Canvas(str(args.destination / name))
    c.setFont("HYSMyeongJo-Medium", 14)
    for i, line in enumerate(rows):
        c.drawString(38, 780 - i * 34, line)
    c.save()


text_pdf("NOUPLOAD-A81.pdf", lines)
text_pdf("NOUPLOAD-MISSING-A81.pdf", [x for x in lines if "공단부담금" not in x])
im = Image.new("RGB", (1270, 670), "white")
draw = ImageDraw.Draw(im)
font = ImageFont.truetype(args.font, 42, index=1)
for i, line in enumerate(lines):
    draw.text((70, 38 + 82 * i), line, fill="black", font=font)
png = str(args.destination / "NOUPLOAD-A81.png")
im.save(png)
Image.new("RGB", (810, 540), "white").save(args.destination / "NOUPLOAD-BLANK-A81.png")
scan = canvas.Canvas(str(args.destination / "NOUPLOAD-SCAN-A81.pdf"))
scan.drawImage(png, 0, 450, width=595, height=310)
scan.save()

text_pdf("NOUPLOAD-BATCH-B82.pdf", [x.replace("PAYLOAD-A81", "PAYLOAD-B82") for x in lines])
(args.destination / "NOUPLOAD-BATCH-COPY-A81.pdf").write_bytes((args.destination / "NOUPLOAD-A81.pdf").read_bytes())

# Multi-page PDF with two distinct receipts, a repeated page, a non-receipt,
# and one unreadable/missing amount. Purely fabricated.
multi = canvas.Canvas(str(args.destination / "NOUPLOAD-ROLLUP-R29.pdf"))
first = [
    "진료비 영수증", "진료일자: 2026-05-02", "요양기관명: 가상한결의원",
    "진료 구분: 통원", "기관종별: 의원", "급여 본인부담금 15,000",
    "공단부담금 25,000", "급여 전액본인부담금 0", "비급여 4,100",
]
second = [
    "진료비 영수증", "진료일자: 2026-05-05", "요양기관명: 가상한결의원",
    "진료 구분: 통원", "기관종별: 의원", "급여 본인부담금 22,000",
    "공단부담금 15,000", "급여 전액본인부담금 0", "비급여 0",
]
for rs in [first, second, first, ["진료비 세부산정내역", "가상 항목 확인용 문서이며 영수증이 아닙니다."],
           ["진료비 영수증", "가상 미판독 검수", "급여 본인부담금 15,000", "비급여 0"]]:
    multi.setFont("HYSMyeongJo-Medium", 14)
    for i, line in enumerate(rs):
        multi.drawString(38, 780 - i * 34, line)
    multi.showPage()
multi.save()


def pair_pdf(name, pages):
    positions = [25, 110, 250, 305, 352, 390, 455, 530, 605, 730]
    bill = canvas.Canvas(str(args.destination / name), pagesize=(850, 792))
    for page in pages:
        bill.setFont("HYSMyeongJo-Medium", 12)
        for i, row in enumerate(page):
            for col, val in enumerate(row.split("|")):
                bill.drawString(positions[col], 760 - 30 * i, val)
        bill.showPage()
    bill.save()


meta_pair = ["진료일자: 2026-06-10", "요양기관명: 가상한결의원", "영수증 번호: DEMO-A188", "환자 성명: 가상인"]
pair_receipt = ["진료비 영수증", *meta_pair, "진료 구분: 통원", "기관종별: 의원",
                "급여 본인부담금 15,000", "공단부담금 25,000", "급여 전액본인부담금 0", "비급여 9,100"]
pair_detail = ["진료비 세부산정내역", *meta_pair,
               "코드|명칭|단가|횟수|일수|총액|본인부담금|공단부담금|전액본인부담금|비급여",
               "AC001|진찰료|40,000|1|1|40,000|15,000|25,000|0|0",
               "BC002|치료상담|7,100|1|1|7,100|0|0|0|7,100",
               "DC003|제증명료|2,000|1|1|2,000|0|0|0|2,000",
               "합계|15,000|25,000|0|9,100"]
pair_pdf("NOUPLOAD-PAIRED.pdf", [pair_detail, pair_receipt])
pair_pdf("NOUPLOAD-PAIR-RECEIPT.pdf", [pair_receipt])
pair_pdf("NOUPLOAD-PAIR-DETAIL.pdf", [pair_detail])

# Request both confirmations without fabricating a receipt identity, then
# require shared outpatient/provider settings for a second receipt.
pair_pdf("NOUPLOAD-NEEDS-REVIEW.pdf", [[first[0], *first[5:]], [second[0], *second[5:]]])
review_scan = canvas.Canvas(str(args.destination / "NOUPLOAD-REVIEW-SCAN.pdf"))
review_scan.drawImage(png, 0, 450, width=595, height=310)
review_scan.save()

# Four identical scanned copies must launch bounded OCR but count only once.
parallel_scan = canvas.Canvas(str(args.destination / "NOUPLOAD-FOUR-SCAN.pdf"))
for _ in range(4):
    parallel_scan.drawImage(png, 0, 450, width=595, height=310)
    parallel_scan.showPage()
parallel_scan.save()

pair_pdf("NOUPLOAD-CONFLICT.pdf", [first, [*second, "합계  12,000  15,000  0  0"]])
pair_pdf("NOUPLOAD-DIGIT.pdf", [[*second, "합계  22,O00  15,000  0  0"]])
pair_pdf("NOUPLOAD-PAIR-CONFLICT.pdf", [pair_receipt, [s.replace("DEMO-A188","DEMO-A189") for s in pair_detail]])
mixed = canvas.Canvas(str(args.destination / "NOUPLOAD-TEXT-SCAN.pdf"))
mixed.setFont("HYSMyeongJo-Medium", 14)
for i, line in enumerate(second):
    mixed.drawString(38, 780-i*34, line)
mixed.showPage()
mixed.drawImage(png, 0, 450, width=595, height=310)
mixed.save()
pair_pdf("NOUPLOAD-PAIR-AMOUNT.pdf", [[s.replace("15,000","25,000") for s in pair_receipt], pair_detail])
