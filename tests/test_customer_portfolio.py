"""Synthetic KB text-PDF regression; no customer material or network access."""
import copy
from io import BytesIO
import unittest
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4

from modules.shared.report_fonts import coverage_fonts
from modules.consultation.analyzer_pdf import extract_kb_pdf, convert_kb, parse_kb_pdf
from modules.consultation.coverage_payments import monthly_summary
from modules.consultation.customer_portfolio import build_portfolio_pdf, SECTION_KEYS


def sample_kb_pdf():
    out=BytesIO()
    c=canvas.Canvas(out,pagesize=A4)
    font,_=coverage_fonts()
    def t(x,y,text):
        c.setFont(font,9);c.drawString(x,A4[1]-y-8,text)
    def header(title):
        t(35,25,"기준담보 가상고객 님의 (35세) 2026-12-01 "+title)
    header("전체 보장현황");t(35,85,"2");c.showPage()
    for index in range(2):
        header("상품별 가입담보상세")
        t(35,79,"가상생명" if index==0 else "가상손해")
        t(35,105,"가상 건강보험 "+str(index+1))
        t(110,140,"가상고객 / 가상고객")
        t(410,140,"월납/20년/100세")
        t(110,160,"2025-01-01~2090-01-01")
        t(410,160,"150,000원" if index==0 else "70,000원 완납")
        t(35,220,"1");t(58,220,"정액");t(95,220,"일반암진단비");t(370,220,"암진단");t(515,220,"3,000만")
        if index==0:
            t(35,245,"2");t(58,245,"실손");t(95,245,"통합의료비");t(370,245,"질병(입원+통원)");t(515,245,"5,000만")
        c.showPage()
    c.save()
    return out.getvalue()


def parsed():
    return parse_kb_pdf(sample_kb_pdf(),"2026-12")
def content(pdf):
    return [p.extract_text() for p in PdfReader(BytesIO(pdf)).pages]

class TestPortfolio(unittest.TestCase):
    def test_real_synthetic_kb_pdf(self):
        data=parsed()
        self.assertEqual(len(data["contracts"]),2)
        self.assertEqual(monthly_summary(data["contracts"])[0],"150,000원")
        b,n=build_portfolio_pdf(data,{"display_name":"가상담당자","position_name":"FP"},as_of="2026-12-31")
        pages=content(b);self.assertEqual(n,16);self.assertEqual(len(pages),16)
        self.assertIn("가상고객",pages[0]);self.assertIn("가상담당자 FP",pages[0])
        self.assertIn("가상담당자 FP 드림",pages[1]);self.assertIn("가상담당자 FP",pages[-1])
        self.assertIn("150,000원",pages[3]);self.assertIn("6,000",pages[4])
        self.assertIn("확인 필요",pages[5])
        self.assertIn("2044년 (추정)",pages[7])
    def test_selected_and_numbered(self):
        b,n=build_portfolio_pdf(parsed(),{"display_name":"김예시","position_name":"팀장"},["advisor","contents","contracts"])
        pages=content(b)
        self.assertEqual(n,3);self.assertEqual(len(pages),3)
        self.assertIn("전체 보험 가입현황",pages[0]);self.assertNotIn("보험금 청구 절차",pages[0])
        self.assertIn("02 / 03",pages[1]);self.assertIn("03 / 03",pages[2]);self.assertIn("김예시 팀장",pages[2])
        self.assertNotIn("고객님께 드리는 편지","".join(pages))
    def test_none_invalid(self):
        for selected in ([],["unknown"]):
            with self.assertRaises(ValueError):build_portfolio_pdf(parsed(),{},selected)
    def test_encrypted_input_existing_parser(self):
        writer=PdfWriter(clone_from=BytesIO(sample_kb_pdf()));writer.encrypt("1234")
        out=BytesIO();writer.write(out)
        data=convert_kb(extract_kb_pdf(out.getvalue(),password="1234"),"2026-12")
        b,n=build_portfolio_pdf(data,{},["diagnosis","contracts"])
        self.assertEqual(n,2);self.assertIn("6,000","".join(content(b)))
    def test_continuations_and_no_mutation(self):
        data=parsed();data["contracts"]*=15
        for item in data["coverages"]:item["values"]*=15
        original=copy.deepcopy(data)
        b,n=build_portfolio_pdf(data,{},["contents","contracts","payments"])
        pages=content(b);self.assertGreater(n,3);self.assertEqual(data,original)
        self.assertIn(f"{n:02d} / {n:02d}",pages[-1])
        self.assertEqual(sum(p.count("가상 건강보험") for p in pages[1:]),60)
    def test_missing_and_unknown_not_zero(self):
        data=parsed()
        data["contracts"][0].update(premium_missing=True,payment_unknown=True,monthly=0)
        data["details"][0]["brief_amount_missing"]=True
        b,n=build_portfolio_pdf(data,{},["contracts","diagnosis"])
        pages=content(b)
        self.assertIn("확인 필요",pages[0]);self.assertIn("확인 필요",pages[1])
        self.assertNotIn("6,000",pages[1])
    def test_every_page_individually(self):
        data=parsed()
        for section in SECTION_KEYS:
            b,n=build_portfolio_pdf(data,{},[section])
            self.assertEqual(n,1,section)
            self.assertEqual(len(content(b)),1,section)

if __name__=="__main__":unittest.main()
