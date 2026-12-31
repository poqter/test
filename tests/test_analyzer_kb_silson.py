"""Synthetic KB indemnity examples. No customer records or network requests."""
from io import BytesIO
from itertools import permutations
import unittest

from openpyxl import load_workbook
from modules.consultation.analyzer_exports import build_analysis_from_data
from modules.consultation.analyzer_pdf import amount, classify, convert_kb
from modules.consultation.analyzer_pdf_ui import apply_review
from modules.consultation.customer_portfolio import build_portfolio_pdf
from pypdf import PdfReader

LABELS = ['질병입원(실손)', '질병통원(실손)', '상해입원(실손)', '상해통원(실손)']
COMBINED = '상해+질병(전체상해 및 전체질병을 포괄)'
ROWS = [('입원의료비', '5,000만'), ('처방조제료', '10만'), ('외래의료비', '20만')]


def analyze(prefix=COMBINED, rows=ROWS):
    details = [dict(number=n, raw=prefix, standard=prefix+suffix, kind='실손',
                    page=2, value=amount(money), brief_amount_missing=money == '-')
               for n, (suffix, money) in enumerate(rows, 39)]
    contract = dict(company='예시보험', product='실손의료비', start='2023-01-03',
                    end='2090-01-03', cycle='월납', years=20, monthly=20000,
                    premium_missing=False, fully_paid=False, pages=[1, 2], rows=details)
    raw = dict(customer_name='가상고객', age='35', source_date='2026-12-31', contracts=[contract])
    return convert_kb(raw, '2026-12')


def limits(data):
    mapped = {row['label']: row['values'][0] for row in data['coverages']}
    return [mapped[k] for k in LABELS]


class TestKBMedical(unittest.TestCase):
    def test_combined_both_orders_and_all_row_orders(self):
        for prefix in (COMBINED, '질병 ＋ 상해', '상해·질병', '질병 및 상해', '상해/질병'):
            for order in permutations(ROWS):
                with self.subTest(prefix=prefix, order=order):
                    data = analyze(prefix, order)
                    self.assertEqual(limits(data), [5000, 20, 5000, 20])
                    rx = next(r for r in data['details'] if r['medical_kind'] == '처방')
                    self.assertEqual((rx['value'], rx['targets']), (10, []))
                    self.assertTrue(rx['summary_excluded'])
                    self.assertFalse(data['issues'])

    def test_separate_causes_and_outpatient_only(self):
        self.assertEqual(limits(analyze('질병(전체질병을 의미)')), [5000, 20, 0, 0])
        self.assertEqual(limits(analyze('상해')), [0, 0, 5000, 20])
        self.assertEqual(limits(analyze('질병', [('통원의료비', '25만')])), [0, 25, 0, 0])
        self.assertEqual(limits(analyze('상해', [('입원의료비', '3,000만')])), [0, 0, 3000, 0])
        self.assertEqual(limits(analyze('상해', [('통원의료비', '30만')] + ROWS)), [0, 0, 5000, 20])

    def test_prescription_only_is_not_a_visit_amount(self):
        self.assertEqual(limits(analyze('질병', [ROWS[1]])), [0, '확인 필요', 0, 0])
        self.assertFalse(classify(dict(kind='실손', standard='질병통원의료비',
                                       raw='질병통원(처방조제료)', value=10))[0])
        self.assertEqual(limits(analyze('질병', [('처방조제료', '-'), ROWS[2]])), [0, 20, 0, 0])

    def test_ambiguous_and_duplicate_amounts(self):
        self.assertEqual(limits(analyze(rows=ROWS+ROWS)), [5000, 20, 5000, 20])
        for conflicting in ('-', '15만'):
            data = analyze(rows=ROWS+[('외래의료비', conflicting)])
            self.assertEqual(limits(data), [5000, '확인 필요', 5000, '확인 필요'])
            self.assertTrue(all(issue['page'] == 2 for issue in data['issues']))
        self.assertEqual(limits(analyze(rows=[('의료비(입원+통원)', '5,000만')])), ['확인 필요']*4)

    def test_fixed_payments_and_other_indemnities_are_not_visit_limits(self):
        for standard, kind in [('질병통원', '정액'), ('상해입원일당', '정액'),
                               ('질병통원도수치료', '실손'), ('상해통원수술비', '실손')]:
            targets, _ = classify(dict(kind=kind, standard=standard, raw=standard, value=5))
            self.assertFalse(set(dict(targets)) & set(LABELS))

    def test_excel_and_portfolio_keep_four_rows(self):
        data = analyze()
        book = load_workbook(BytesIO(build_analysis_from_data(data)[0]))
        rows = [r for r in book['보장 분석'].values if '(실손)' in str(r[2])]
        self.assertEqual([r[2].replace(' ', '') for r in rows], LABELS)
        self.assertEqual([r[3] for r in rows], [5000, 20, 5000, 20])
        pdf, count = build_portfolio_pdf(data, {}, ['coverage'])
        self.assertEqual(count, 1)
        text = PdfReader(BytesIO(pdf)).pages[0].extract_text()
        self.assertEqual(text.count('5,000만원'), 2)
        self.assertEqual(text.count('20만원'), 2)
        for term in ('10만원', '30만원', '미분류', '확인 필요'):
            self.assertNotIn(term, text)

    def test_manual_review_and_pending_excel_total(self):
        data = analyze('질병', [('입원의료비', '-')])
        self.assertEqual(limits(data)[0], '확인 필요')
        book = load_workbook(BytesIO(build_analysis_from_data(data)[0]))
        sheet = book['보장 분석']
        row = next(r for r in sheet.values if r[2] == '질병 입원(실손)')
        self.assertIn('확인 필요', row[0])
        self.assertEqual(row[3], '확인 필요')
        edits = [{'1번': '3000' if c['label'] == LABELS[0] else str(c['values'][0])}
                 for c in data['coverages']]
        self.assertEqual(limits(apply_review(data, '가상고객', 35, edits))[0], 3000)
        self.assertEqual(limits(data)[0], '확인 필요')

    def test_summary_table_never_overrides_a_known_visit_limit(self):
        from modules.consultation.coverage_brief_values import coverage_value_reader
        matrix = {'질병통원의료비': {'total': '30만'}, '일반암': {'total': '3,000만'}}
        data = analyze()
        rows = {row['label']: row for row in data['coverages']}
        read = coverage_value_reader(matrix, rows)
        self.assertEqual(read('질병통원의료비'), 20)
        self.assertEqual(read('일반암'), 3000)
        only_inpatient = analyze('질병', [ROWS[0]])
        rows = {r['label']: r for r in only_inpatient['coverages']}
        self.assertEqual(coverage_value_reader(matrix, rows)('질병통원의료비'), 30)

    def test_optional_medical_edits_in_both_entry_points(self):
        from contextlib import nullcontext
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        from modules.consultation.analyzer_pdf_ui import review_medical_limits
        data = analyze('질병', [('입원의료비', '-'), ROWS[2]])
        st = SimpleNamespace(expander=lambda *_: nullcontext(), caption=Mock(),
                             number_input=Mock(side_effect=[None, 3000, 0, 3000]))
        with patch.dict('sys.modules', {'streamlit': st}):
            untouched = review_medical_limits(data, 'a', 'kb_')
            self.assertIs(untouched, data)
            edited = review_medical_limits(data, 'a', 'kb_')
            zero = review_medical_limits(data, 'b', 'cert_kb_')
            other = review_medical_limits(data, 'b', 'cert_kb_')
            self.assertEqual(limits(edited), [3000, 20, 0, 0])
            self.assertEqual(limits(zero), [0, 20, 0, 0])
            self.assertEqual(limits(other), limits(edited))
            self.assertEqual(limits(data), ['확인 필요', 20, 0, 0])
            self.assertTrue(edited['details'][0]['brief_amount_missing'])
            self.assertNotEqual(st.number_input.call_args_list[0].kwargs['key'],
                                st.number_input.call_args_list[2].kwargs['key'])
            self.assertEqual(st.number_input.call_count, 4)
        pdf, _ = build_portfolio_pdf(edited, {}, ['coverage'])
        self.assertIn('3,000만원', PdfReader(BytesIO(pdf)).pages[0].extract_text())
        ws = load_workbook(BytesIO(build_analysis_from_data(edited)[0]))['보장 분석']
        self.assertEqual(next(row[3] for row in ws.values if row[2] == '질병 입원(실손)'), 3000)
