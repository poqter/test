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
    assert sha256(json.dumps(pages, ensure_ascii=False).encode()).hexdigest() == (
        "03c1d83fea15d2e51b7fb517085b1ebb0ff5a0442690e644de7eaa4bdb73ab85"
    )
