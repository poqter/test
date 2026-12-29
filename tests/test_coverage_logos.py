"""Exercise the real ReportLab paths without uploading any customer records."""
from io import BytesIO

import pdfplumber
import pytest
from PIL import Image
from reportlab.lib.utils import ImageReader

from modules.consultation import coverage_logos as logos
from modules.consultation.coverage_signature import CONTRACT_LOGOS, INSURERS, build_signature
from modules.consultation.coverage_visual_brief import brief_pdf
from test_analyzer_kb_pdf import convert_kb, fixture


def test_every_bundled_and_referenced_insurer_logo_decodes():
    # Do not let the production text fallback mask a bad asset during CI.
    required = set(CONTRACT_LOGOS.values()) | {key for _, key in INSURERS}
    bundled = {path.stem for path in logos.LOGO_DIR.glob("*.png")}
    assert required <= bundled
    for key in sorted(bundled):
        path = logos.LOGO_DIR / (key + ".png")
        with Image.open(path, formats=["PNG"]) as image:
            image.verify()
        assert ImageReader(str(path)).getRGBData(), key
        assert logos.logo_data(key), key


@pytest.mark.parametrize("condition", ["ok", "missing", "corrupt", "truncated"])
def test_insurer_names_and_coverage_survive_logo_loss(condition, tmp_path, monkeypatch):
    raw = fixture()
    raw["history"] = []
    raw["contracts"][0].update(company="처브라이프생명", maturity="만기")
    data = convert_kb(raw, "2026-01")
    with Image.open(logos.LOGO_DIR / "chubb_life.png") as image:
        original_size = image.size
    if condition != "ok":
        # Cover, contract summary and customer brief use different rendering paths.
        for path in logos.LOGO_DIR.glob("*.png"):
            if path.stem in ("hanwha_life", "chubb_life"):
                if condition != "missing":
                    broken = b"bad png" if condition == "corrupt" else path.read_bytes()[:-12]
                    (tmp_path / path.name).write_bytes(broken)
            else:
                (tmp_path / path.name).write_bytes(path.read_bytes())
        monkeypatch.setattr(logos, "LOGO_DIR", tmp_path)
    reports = (build_signature(data, {}), brief_pdf(data))
    for i, content in enumerate(reports):
        with pdfplumber.open(BytesIO(content)) as pdf:
            if i == 0:
                assert "한화생명" in "".join(pdf.pages[0].extract_text().split())
            text = ["".join(page.extract_text().split()) for page in pdf.pages]
            marker = "님의계약현황" if i == 0 else "계약별암담보"
            index = next(j for j, value in enumerate(text) if marker in value)
            assert "처브라이프생명" in text[index]
            assert "암진단비" in "".join(text)
            logos_on_page = [im for im in pdf.pages[index].images if im["srcsize"] == original_size]
            assert bool(logos_on_page) == (condition == "ok")


def test_korea_post_symbol_is_print_ready_in_both_reports():
    # A 16x7 favicon previously passed PNG decoding but broke up when printed.
    raw = fixture()
    raw["history"] = []
    raw["contracts"][0].update(company="우정사업본부", maturity="만기")
    data = convert_kb(raw, "2026-01")
    for name in ("우정사업본부", "우체국보험", "우체국"):
        assert CONTRACT_LOGOS[name] == "epost"
    _, w, h = logos.logo_data("epost")
    for content, marker in (
        (build_signature(data, {}), "님의계약현황"),
        (brief_pdf(data), "계약별암담보"),
    ):
        with pdfplumber.open(BytesIO(content)) as pdf:
            page = next(p for p in pdf.pages if marker in "".join(p.extract_text().split()))
            assert "우정사업본부" in "".join(page.extract_text().split())
            image = next(i for i in page.images if i["srcsize"] == (w, h))
            assert image["width"] / image["height"] == pytest.approx(w / h, rel=0.01)
            assert min(w * 72 / image["width"], h * 72 / image["height"]) >= 600
