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
