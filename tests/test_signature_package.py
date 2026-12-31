"""No live accounts or real policy material. Test the same files as both menus."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

from pypdf import PdfReader
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm

from modules.consultation.customer_portfolio import (
    SECTION_KEYS,
    _canvas,
    build_portfolio_pdf,
    build_print_set,
)
from modules.consultation.signature_art import (
    DEFAULT_DESIGN,
    DESIGNS,
    LENGTHS,
    WIDTHS,
    SignatureArt,
)
from modules.shared.paths import PROJECT_ROOT


def reader(data):
    return PdfReader(BytesIO(data))


class TestSignaturePackage(unittest.TestCase):
    def test_design_is_shared_by_every_sheet(self):
        self.assertEqual(DEFAULT_DESIGN, "C")
        self.assertEqual(list(DESIGNS.values()), ["은행잎", "아르데코", "올리브 화관", "동백꽃"])
        content = [set() for _ in range(10)]
        for key, label in DESIGNS.items():
            self.assertTrue((PROJECT_ROOT / "assets" / "portfolio" / (key + ".png")).is_file())
            files, n = build_print_set(
                {"customer_name": "예시고객"},
                {"display_name": "가상담당", "position_name": "FP", "phone": "010-0000-0000"},
                SECTION_KEYS,
                design=key,
            )
            self.assertEqual(n, 8)
            self.assertEqual(set(files), {"all", "front", "inserts", "spine"})
            for pdf in files.values():
                doc = reader(pdf)
                self.assertIn(label, doc.metadata.subject)
                self.assertEqual(doc.viewer_preferences.print_scaling, "/None")
            pages = reader(files["all"]).pages
            self.assertEqual(len(pages), 10)
            self.assertNotIn("예시고객", pages[0].extract_text() + pages[-1].extract_text())
            self.assertNotIn("가상담당", pages[-1].extract_text())
            self.assertIn("가상담당 FP", pages[0].extract_text())
            self.assertIn("예시고객", pages[1].extract_text())
            self.assertIn("가상담당 FP 드림", pages[2].extract_text())
            self.assertIn("010-0000-0000", pages[8].extract_text())
            self.assertIn(label, pages[-1].extract_text())
            self.assertEqual(
                pages[2]["/Annots"][0].get_object()["/Dest"][0].idnum, pages[3].indirect_reference.idnum
            )
            for i, page in enumerate(pages):
                self.assertAlmostEqual(float(page.mediabox.width), A4[0], places=2)
                self.assertAlmostEqual(float(page.mediabox.height), A4[1], places=2)
                content[i].add(page.get_contents().get_data())
        self.assertTrue(all(len(versions) == 4 for versions in content))

    def test_exterior_only_and_custom_dimensions(self):
        files, n = build_print_set({}, {}, [], width=60, length=240)
        self.assertEqual(n, 0)
        self.assertNotIn("inserts", files)
        pages = reader(files["all"]).pages
        self.assertEqual(len(pages), 2)
        self.assertIn("60 x 240 mm", pages[1].extract_text())
        for kwargs in ({"design": "E"}, {"width": 0}, {"length": 260}):
            with self.assertRaises(ValueError):
                build_print_set({}, {}, [], **kwargs)

    def test_all_cut_sizes(self):
        self.assertEqual(len(WIDTHS) * len(LENGTHS), 24)
        for w in WIDTHS:
            for h in LENGTHS:
                out = BytesIO()
                c = _canvas(out, "C", "라벨")
                SignatureArt(c, "C").label(w, h)
                c.save()
                # Match the four horizontal and four vertical crop marks.
                ops = reader(out.getvalue()).pages[0].get_contents().operations
                xs, ys = [], []
                for i, (coords, op) in enumerate(ops):
                    if op != b"l" or ops[i - 1][1] != b"m":
                        continue
                    x, y = ops[i - 1][0]
                    a, b = coords
                    if x == a and abs(abs(y - b) - 8) < 0.002:
                        xs.append(float(x))
                    if y == b and abs(abs(a - x) - 8) < 0.002:
                        ys.append(float(y))
                self.assertAlmostEqual((max(xs) - min(xs)) / mm, w, places=2)
                self.assertAlmostEqual((max(ys) - min(ys)) / mm, h, places=2)

    def test_no_cross_customer_state(self):
        def make(i):
            design = list(DESIGNS)[i % 4]
            pdf, _ = build_portfolio_pdf({"customer_name": f"가상{i}호"}, {}, ["letter"], design=design)
            doc = reader(pdf)
            return doc.metadata.subject, doc.pages[0].extract_text()

        with ThreadPoolExecutor(max_workers=4) as pool:
            for i, (subject, text) in enumerate(pool.map(make, range(8))):
                self.assertIn(list(DESIGNS.values())[i % 4], subject)
                self.assertIn(f"가상{i}호", text)
                self.assertEqual(text.count("가상"), 1)

    def test_selective_pages_keep_relative_references(self):
        files, n = build_print_set({"common_only": True}, {}, ["claim_guide", "advisor"], design="B")
        self.assertEqual(n, 2)
        doc = reader(files["all"])
        self.assertIn("2쪽", doc.pages[1].extract_text())
        self.assertNotIn("8쪽", doc.pages[1].extract_text())
        self.assertEqual(
            doc.pages[1]["/Annots"][0].get_object()["/Dest"][0].idnum, doc.pages[2].indirect_reference.idnum
        )
        files, n = build_print_set({"common_only": True}, {}, ["claim_guide"], design="B")
        self.assertNotIn("쪽에 있는", reader(files["inserts"]).pages[0].extract_text())


if __name__ == "__main__":
    unittest.main()
