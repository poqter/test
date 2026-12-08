"""Read only the selected page, in memory. No external OCR or shared cache."""
import io
import re
import subprocess

import pdfplumber
from PIL import Image, ImageOps

from .silson_rules import FIELDS


def read_page(data, pdf, page_number, rotation=0):
    if pdf:
        with pdfplumber.open(io.BytesIO(data)) as doc:
            page = doc.pages[page_number - 1]
            native = page.extract_text(layout=True) or ""
            if len(native.strip()) > 20:
                return native
            picture = page.to_image(resolution=220).original
    else:
        picture = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
    if rotation:
        picture = picture.rotate(rotation, expand=True)
    picture.thumbnail((2400, 3200))
    buf = io.BytesIO()
    picture.convert("L").save(buf, format="PNG")
    result = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", "kor+eng", "--psm", "6"],
        input=buf.getvalue(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        check=True, timeout=25,
    )
    return result.stdout.decode("utf-8")


def amounts(text):
    values = {}
    for key in FIELDS:
        label = r"\s*".join(key.replace(" ", ""))
        hits = re.findall(r"(?m)^\s*" + label + r"\s*[:：]?\s*([0-9]+(?:,[0-9]{3})*)\s*원?\s*$", text)
        values[key] = int(hits[0].replace(",", "")) if len(hits) == 1 else None
    # Korean receipt tables have a two-row heading; require all four column
    # names in order and exactly four amounts on a unique total row.
    compact = re.sub(r"\s+", "", text)
    labels = re.search(r"본인부담금.{0,60}공단부담금", compact)
    if labels and "전액본인부담" in compact and "비급여" in compact:
        totals = []
        for line in text.splitlines():
            if not re.match(r"^\s*합\s*계\s+", line):
                continue
            cells = re.sub(r"^\s*합\s*계\s+", "", line).split()
            if len(cells) == 4 and all(re.fullmatch(r"\d+|\d{1,3}(?:,\d{3})+", cell) for cell in cells):
                totals.append([int(cell.replace(",", "")) for cell in cells])
        if len(totals) == 1:
            for key, value in zip(FIELDS, totals[0]):
                if values[key] is None:
                    values[key] = value
    # Itemized statements print total charges before the four liability columns.
    # Reconcile the row before accepting any of its amounts.
    if labels and "전액본인부담" in compact and "비급여" in compact:
        totals = re.findall(r"(?m)^\s*합\s*계[ \t]+([0-9,]+(?:[ \t]+[0-9,]+){4})[ \t]*$", text)
        if len(totals) == 1:
            gross, *parts = [int(token.replace(",", "")) for token in totals[0].split()]
            if gross == sum(parts):
                return dict(zip(FIELDS, parts))
    return values


def detail_rows(text):
    rows = []
    for line in text.splitlines():
        cells = re.split(r"\s{2,}|\t+", line.strip())
        if len(cells) < 2 or not re.fullmatch(r"[\d,]+(?:원)?", cells[-1]):
            continue
        if any(word in line for word in ("합계", "소계", "조정금액")):
            continue
        name = cells[-2]
        if not re.search("[가-힣A-Za-z]", name):
            continue
        code = next((v for v in cells[:-2] if re.fullmatch(r"[A-Z][A-Z0-9]{3,}", v)), "")
        certificate = any(v in name for v in ("진단서 발급", "진단서발급", "사본발급", "제증명료"))
        rows.append({"항목명": name, "코드": code, "금액": int(cells[-1].rstrip("원").replace(",", "")),
                     "분류": "계산에서 제외" if certificate else "확인 필요",
                     "이유": "서류 발급 비용" if certificate else "치료 목적·특약 확인"})
    return rows
