import unittest
from io import BytesIO

from PIL import Image
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas

from modules.consultation.silson_documents import amounts, detail_rows, read_page
from modules.consultation.silson_rules import estimate, PLANS
from modules.shell.app_registry import APP_BY_ID, home_tools


class EstimateTests(unittest.TestCase):
    def test_home(self):
        self.assertEqual(home_tools("consult")[-2:], ("image_to_pdf", "silson_estimate"))
        self.assertNotIn("silson_estimate", home_tools("compare"))
        self.assertTrue(APP_BY_ID["silson_estimate"].enabled)

    def test_outpatient(self):
        self.assertEqual(estimate(PLANS[4], False, "병원", 200000, 300000, 0, 200000), 120000)
        self.assertIsNone(estimate(PLANS[4], False, "병원", 200000, None, 0, 200000))
        bills = [223290, 13500, 16250, 15360, 11200, 14280, 13860]
        self.assertEqual(sum(estimate(PLANS[0], False, "종합병원", x, None, 0, 100000) for x in bills), 154450)

    def test_combined_remaining_limit(self):
        self.assertEqual(estimate(PLANS[3], False, "병원", 200000, 300000, 100000, 100000), 100000)

    def test_pdf(self):
        buf = BytesIO()
        c = canvas.Canvas(buf)
        pdfmetrics.registerFont(UnicodeCIDFont("HYSMyeongJo-Medium"))
        c.setFont("HYSMyeongJo-Medium", 14)
        for idx, line in enumerate(["급여 본인부담금 200,000", "공단부담금 300,000", "비급여 0"]):
            c.drawString(50, 700-30*idx, line)
        c.save()
        result = amounts(read_page(buf.getvalue(), True, 1))
        self.assertEqual(result["급여 본인부담금"], 200000)
        self.assertEqual(result["공단부담금"], 300000)
        self.assertEqual(result["비급여"], 0)
        self.assertIsNone(result["급여 전액본인부담금"])

    def test_unreadable(self):
        buf = BytesIO()
        Image.new("RGB", (300, 120), "white").save(buf, format="PNG")
        self.assertTrue(all(v is None for v in amounts(read_page(buf.getvalue(), False, 1)).values()))

    def test_details(self):
        rows = detail_rows("A123  제증명료  10,000\nX321  치료재료  6,000\n합계  16,000")
        self.assertEqual([r["분류"] for r in rows], ["계산에서 제외", "확인 필요"])
