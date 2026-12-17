"""Exercise generated PDFs and Excel with anonymous contracts only."""
from copy import deepcopy
from io import BytesIO

from openpyxl import load_workbook
import pdfplumber
from pypdf import PdfReader
import pytest

from modules.consultation.analyzer_exports import build_analysis_from_data
from modules.consultation.analyzer_pdf import convert_kb
from modules.consultation.analyzer_state import reset_for_upload
from modules.consultation.coverage_payments import monthly_summary, payment_status
from modules.consultation.coverage_signature import build_signature
from modules.consultation.coverage_visual_brief import brief_pdf
from test_analyzer_kb_pdf import fixture


def sample(*items):
    raw = fixture()
    raw["history"] = []
    base = raw["contracts"][0]
    raw["contracts"] = [
        dict(deepcopy(base), **{"maturity": "90세", "product": f"가상상품{i}", **item})
        for i, item in enumerate(items, 1)
    ]
    return convert_kb(raw, "2026-12")


def read(report):
    return ["".join(p.extract_text().split()) for p in PdfReader(BytesIO(report)).pages]


def test_mixed_portfolio_retains_all_coverages_and_only_sums_current_premiums():
    data = sample(
        dict(start="2020-01-01", monthly=100000),
        dict(start="2021-01-01", monthly=120000, fully_paid=True),
        dict(start="2017-01-01", years=10, monthly=80000),
        dict(start="2024-06-01", premium_missing=True, monthly=0),
        dict(start="2023-01-01", monthly=130000),
    )
    pages = read(build_signature(data, {"display_name": "예시담당", "position_name": "FP"}))
    assert "담당자예시담당FP" in pages[0]
    assert "현재납입월보험료" in pages[1] and "230,000원" in pages[1] and "430,000원" not in pages[1]
    for status in ("유지계약5건", "납입중2건", "완납1건", "완납추정1건", "확인필요1건"):
        assert status in pages[1]
    detail = [p for p in pages if "계약별상세내역" in p]
    assert len(detail) == 5
    for title in ("납입횟수", "총보험료", "납입완료", "납입예정"):
        assert all(title in page for page in detail)
    regular = next(p for p in detail if "가상상품1" in p)
    assert all(value in regular for value in ("84/240회", "24,000,000원", "8,400,000원",
                                                "15,600,000원", "35%", "남은기간13년"))
    assert "납입진행률100%" in next(p for p in detail if "가상상품2" in p)
    assert "완납추정" in next(p for p in detail if "가상상품3" in p)
    missing = next(p for p in detail if "가상상품4" in p)
    assert "산출불가" in missing and "납입진행률" not in missing
    assert all("암진단비" in page for page in detail)
    assert "현재납입월보험료230,000원" in read(brief_pdf(data))[1]
    book = load_workbook(BytesIO(build_analysis_from_data(data)[0]))
    sheet = book["보장 분석"]
    assert sheet["A7"].value == "=SUM(D7:H7)"
    assert sum(c.value for c in sheet[7][3:] if c.data_type == "n" and c.value) == 230000
    book.close()


@pytest.mark.parametrize("items,expected", [
    ([dict(fully_paid=True), dict(start="1999-01-01")], "0원"),
    ([dict(premium_missing=True, monthly=0)], "확인 필요"),
    ([dict(fully_paid=True), dict(monthly=0, premium_missing=True)], "확인 필요"),
    ([dict(payment_waived=True), dict(cycle="일시납"), dict(cycle="연납")], "0원"),
    ([dict(payment_waived=True), dict(monthly=40000)], "40,000원"),
])
def test_no_active_premiums_are_distinct_from_unknown(items, expected):
    data = sample(*items)
    assert monthly_summary(data["contracts"])[0] == expected
    assert ("현재납입월보험료" + expected.replace(" ", "")) in read(brief_pdf(data))[1]
    pages = read(build_signature(data, {}))
    assert "담당자" not in pages[0]
    assert expected.replace(" ", "") in pages[1]


def test_excel_input_does_not_count_paid_or_nonmonthly_premiums():
    row = dict(payment_cycle="월납", monthly=52000, payment_count="120/120회")
    rows = [row, dict(row, payment_count="2/240회"), dict(row, payment_cycle="일시납", payment_count="")]
    assert monthly_summary(rows)[0] == "52,000원"
    assert payment_status(dict(row, payment_count="12/240회", remaining=0)) == "납입 중"


def test_cover_mask_long_name_and_repeated_headers():
    data = sample(dict(start="2020-01-01", monthly=120000))
    data["kb"]["contracts"][0]["rows"] *= 90
    long_name = "가나다" * 10
    result = build_signature(data, {"display_name": long_name, "position_name": "부지점장"})
    with pdfplumber.open(BytesIO(result)) as doc:
        cover = doc.pages[0]
        logo = next(im for im in cover.images if im["srcsize"] == (375, 105))
        assert logo["stream"].attrs["Mask"] == [248, 255, 248, 255, 248, 255]
        staff = cover.crop((374, 605, 560, 670))
        assert long_name + "부지점장" in "".join(staff.extract_text().split())
    detail = [p for p in read(result) if "암진단비" in p and "담보분류" in p]
    assert len(detail) >= 3
    assert all("84/240회" in p and "28,800,000원" in p and "가입금액" in p for p in detail)


def test_new_upload_clears_staff_fields():
    state = {"kb_cover_owner": "before", "kb_cover_name": "예시", "kb_cover_show": False,
             "kb_cover_position": "FP", "login_profile": {"display_name": "본인"}}
    reset_for_upload(state, b"next customer")
    assert not any(k.startswith("kb_cover") for k in state)
    assert state["login_profile"]["display_name"] == "본인"


def test_kb_payment_markers_are_read_from_premium_only():
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen.canvas import Canvas
    from modules.consultation.analyzer_pdf import extract_kb_pdf
    from modules.shared.report_fonts import coverage_fonts

    buf = BytesIO()
    canvas = Canvas(buf, pagesize=A4)
    def put(x, y, text):
        canvas.setFont(coverage_fonts()[0], 9)
        canvas.drawString(x, A4[1] - y, text)
    put(31, 41, "가상고객 님의 (35세) 기준담보 전체 보장현황 2026-01-15")
    put(37, 94, "4")
    canvas.showPage()
    for premium in ("90,000원 납입 완료", "90,000원 (완납)", "90,000원 납입 면제", "55,000원"):
        put(31, 41, "가상고객 님의 (35세) 기준담보 상품별 가입담보상세 2026-01-15")
        for x, y, text in [(34, 88, "가상보험"), (34, 109, "납입면제특약 포함"),
                           (411, 147, "월납/20년/90세"), (112, 168, "2025-01-01~2080-01-01"),
                           (411, 168, premium), (31, 220, "1"), (61, 220, "정액"),
                           (96, 220, "암진단비"), (375, 220, "암진단"), (515, 220, "2,000만")]:
            put(x, y, text)
        canvas.showPage()
    canvas.save()
    data = convert_kb(extract_kb_pdf(buf.getvalue()), "2026-12")
    assert monthly_summary(data["contracts"]) == ("55,000원", {"완납": 2, "납입면제": 1, "납입 중": 1})
