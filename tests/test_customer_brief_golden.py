"""Compare all six pages of the pre-refactor synthetic report."""
from hashlib import sha256
from io import BytesIO
import json

from pypdf import PdfReader
from test_analyzer_kb_pdf import convert_kb, fixture
from modules.consultation.coverage_visual_brief import brief_pdf


def test_synthetic_report_matches_approved_pages():
    report = brief_pdf(convert_kb(fixture(), '2026-01'))
    pages = [page.extract_text() for page in PdfReader(BytesIO(report)).pages]
    assert len(pages) == 6
    # The only text change to this all-active fixture is the monthly label on page 2.
    assert "현재 납입 월 보험료 10,000원" in pages[1]
    assert sha256(json.dumps(pages, ensure_ascii=False).encode()).hexdigest() == (
        "b6e03a167f43e64b5b9e51ddf1d5984b4ece81db5decccae6ad8cb5a472ddf9f"
    )
