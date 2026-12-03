"""Offline regression tests; customer files are never bundled with the patch."""
import copy
from io import BytesIO
import unittest
from openpyxl import load_workbook
from modules.consultation.analyzer_pdf import amount, classify, convert_kb, extract_kb_pdf
from modules.consultation.analyzer_pdf_ui import apply_review
from modules.consultation.analyzer_exports import build_analysis_from_data


def fixture():
    return dict(customer_name='테스트',age='35',source_date='2026-01-29',contracts=[dict(
        company='테스트보험',product='합성보험',start='2025-12-29',end='2080-12-29',cycle='월납',
        years=20,monthly=10000,premium_missing=False,fully_paid=False,pages=[7],rows=[
            dict(number=1,kind='정액',raw='암진단비',standard='암진단',value=1000,page=7)])])


class TestKBPDF(unittest.TestCase):
    def test_amount_units(self):
        self.assertEqual(amount('1억 2,000만'),12000)
        self.assertEqual(amount('5,000원'),.5)
        self.assertEqual(amount('3.5만'),3.5)
        self.assertEqual(amount('0'),0)
        with self.assertRaises(ValueError):amount('알수없음')

    def test_disability_threshold(self):
        targets,reason=classify(dict(kind='정액',raw='상해후유장해(20~100%)',standard='상해후유장해',value=100))
        self.assertNotIn('재해(상해)장해3%일경우',dict(targets))
        self.assertIn('제외',reason)

    def test_targeted_drug_not_radiation(self):
        base=dict(kind='정액',standard='고액항암치료비',value=1000)
        self.assertTrue(classify(dict(base,raw='표적항암약물허가치료비'))[0])
        self.assertFalse(classify(dict(base,raw='표적항암방사선치료비'))[0])

    def test_zoster_eye_not_general(self):
        self.assertFalse(classify(dict(kind='정액',standard='특정질병진단',raw='대상포진눈병진단비',value=100))[0])

    def test_confirmed_names_and_conditional_limits(self):
        cases = [
            ('특정암진단', '재진단암진단비', '이차암(재진단,계속암)', 1000),
            ('특정암진단', '특정암진단비', None, None),
            ('특정질병진단', '통풍진단특약', '통풍진단비', 1000),
            ('특정질병진단', '대상포진진단특약', '대상포진진단비', 1000),
            ('특정질병진단', '대상포진눈병진단특약', None, None),
            ('고액항암치료비', '표적항암약물허가치료비', '표적항암약물허가치료비', 1000),
            ('고액항암치료비', '표적항암약물특정표적방사선허가치료비', '표적항암약물허가치료비', '확인 필요'),
            ('장기간병요양진단(1,2급)', '장기요양연금', '장기간병요양진단(1,2급)', '확인 필요'),
            ('변호사선임비용', '자동차사고변호사선임비용(심급별)', '변호사선임비용', '확인 필요'),
        ]
        for standard, name, label, expected in cases:
            with self.subTest(name=name):
                raw = fixture()
                raw['contracts'][0]['rows'][0].update(standard=standard, raw=name)
                data = convert_kb(raw, '2026-01')
                self.assertEqual(data['details'][0]['targets'], [label] if label else [])
                if label:
                    values = {item['label']: item['values'][0] for item in data['coverages']}
                    self.assertEqual(values[label], expected)

    def test_month_count_and_bound(self):
        raw=fixture();data=convert_kb(raw,'2026-01')
        self.assertEqual(data['contracts'][0]['payment_count'],'2/240회')
        self.assertEqual(data['contracts'][0]['paid'],20000)
        self.assertEqual(convert_kb(raw,'2050-01')['contracts'][0]['payment_count'],'240/240회')
        with self.assertRaises(ValueError):convert_kb(raw,'2025-12')

    def test_unknown_payment(self):
        raw=fixture();raw['contracts'][0]['premium_missing']=True;raw['contracts'][0]['monthly']=0
        self.assertTrue(convert_kb(raw,'2026-01')['contracts'][0]['payment_unknown'])

    def test_combined_limit_not_double_sum(self):
        raw=fixture();r=raw['contracts'][0]['rows'][0]
        r.update(kind='실손',standard='질병(전체질병을 의미)의료비(입원+통원)')
        data=convert_kb(raw,'2026-01')
        vals={x['label']:x['values'][0] for x in data['coverages']}
        self.assertEqual(vals['질병입원(실손)'],'확인 필요')
        self.assertEqual(vals['질병통원(실손)'],'확인 필요')

    def test_unmapped_retained(self):
        raw=fixture();raw['contracts'][0]['rows'][0]['standard']='null'
        data=convert_kb(raw,'2026-01');self.assertEqual(len(data['details']),1)
        self.assertEqual(data['details'][0]['targets'],[])

    def test_bad_pdf_rejected(self):
        with self.assertRaises(ValueError):extract_kb_pdf(b'not a pdf')

    def test_optional_review_and_validation(self):
        data=convert_kb(fixture(),'2026-01')
        payload, _, _ = build_analysis_from_data(data)
        self.assertGreater(len(payload), 0)
        rows=[{'1번':str(x['values'][0])} for x in data['coverages']]
        with self.assertRaises(ValueError):apply_review(data,'=formula',35,rows)
        bad=copy.deepcopy(rows);bad[0]['1번']='-1'
        with self.assertRaises(ValueError):apply_review(data,'테스트',35,bad)
        reviewed=apply_review(data,'테스트',35,rows)
        result,_,_=build_analysis_from_data(reviewed)
        w=load_workbook(BytesIO(result));self.assertEqual(w.sheetnames,['보장 분석','보장 제안서'])
        self.assertIn('35세',w['보장 분석']['A1'].value)
        self.assertEqual(w['보장 분석']['A7'].value, '=SUM(D7:D7)')

    def test_review_does_not_mutate_parser(self):
        data=convert_kb(fixture(),'2026-01');rows=[{'1번':str(x['values'][0])} for x in data['coverages']]
        rows[0]['1번']='500'
        result=apply_review(data,'테스트',35,rows)
        self.assertEqual(data['coverages'][0]['values'][0],0)
        self.assertEqual(result['coverages'][0]['values'][0],500)


if __name__=='__main__':unittest.main()


def test_kb_general_death_is_exported_above_illness_death():
    raw = fixture()
    raw['contracts'][0]['rows'].append(
        dict(number=2, kind='정액', raw='일반사망', standard='일반사망', value=3000, page=7)
    )
    data = convert_kb(raw, '2026-01')
    payload, _, _ = build_analysis_from_data(data)
    workbook = load_workbook(BytesIO(payload))
    sheet = workbook['보장 분석']
    for row in range(1, sheet.max_row):
        if sheet.cell(row, 3).value == '일반 사망':
            assert sheet.cell(row, 4).value == 3000
            assert sheet.cell(row + 1, 3).value == '질병 사망'
            break
    else:
        raise AssertionError('일반 사망 행 누락')


def test_bundled_workbook_has_automatic_selection():
    from modules.consultation.analyzer_model import DEFAULT_COVERAGES, parse_source_file
    from modules.consultation.analyzer_sample import sample_workbook

    data = parse_source_file(sample_workbook())
    assert {'일반암', '질병입원'} <= {
        item['label'] for item in data['coverages'] if item['label'] in DEFAULT_COVERAGES
    }


def test_surgery_maxima_preserve_two_identical_contracts():
    raw = fixture()
    contract = raw['contracts'][0]
    contract['rows'] = [
        dict(number=i, kind='정액', raw=f'질병수술 {i}종', standard='질병종수술', value=v, page=7)
        for i, v in enumerate([10, 30, 50, 500, 1000], 1)
    ]
    raw['contracts'].append(copy.deepcopy(contract))
    result = convert_kb(raw, '2026-01')
    row = next(r for r in result['coverages'] if r['label'] == '질병종수술')
    assert row['values'] == [1000, 1000]
    assert len(result['details']) == 10


def test_indemnity_components_require_all_three_and_matching_total():
    from modules.consultation.coverage_signature import components
    rows = [dict(standard='비급여'+kind, kind='실손', value=value)
            for kind,value in [('도수',350),('주사',250),('MRI',300)]]
    assert components({'rows': rows}, '3대비급여실손', '900만') == [350,250,300]
    assert components({'rows': rows}, '3대비급여실손', '800만') is None
    assert components({'rows': rows[:2]}, '3대비급여실손', '600만') is None


def test_signature_wraps_party_names_and_preserves_both_stars():
    import pdfplumber
    from modules.consultation.coverage_signature import build_signature

    for insured, expected_stars in (("가상피보험자", 2), ("가상계약자", 0)):
        raw = fixture()
        raw["history"] = []
        raw["contracts"][0].update(holder="가상계약자", insured=insured, maturity="만기")
        report = build_signature(convert_kb(raw, "2026-01"), {})
        with pdfplumber.open(BytesIO(report)) as pdf:
            summary = next(page for page in pdf.pages if "님의 계약 현황" in page.extract_text())
            names = "".join(summary.extract_text().split())
            assert "가상계약자" in names and insured in names
            stars = [image for image in summary.images
                     if abs(image["width"] - 8) < 0.01 and abs(image["height"] - 8) < 0.01]
            assert len(stars) == expected_stars
