import unittest
import itertools
import json
from pathlib import Path
import shutil
import subprocess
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

    def test_browser_module_has_no_sensitive_component_messages(self):
        source = Path("modules/consultation/silson_local/app.mjs").read_text()
        entry = Path("modules/consultation/silson_estimate.py").read_text()
        self.assertNotIn("setComponentValue", source)
        self.assertNotIn("file_uploader", entry)
        self.assertNotIn("subprocess", entry)

    @unittest.skipUnless(shutil.which("node"), "Node needed for browser/Python rule parity")
    def test_browser_rule_parity(self):
        cases = []
        for plan, inpatient, hospital, covered, fund, nc, cap, deductible in itertools.product(
            range(5), (False, True), ("의원", "병원", "종합병원", "상급종합병원"),
            (0, 15001, 200003), (None, 0, 25002), (0, 4100, 61789),
            (0, 40001, 999999), (0, 5000),
        ):
            cases.append([
                [plan, "입원" if inpatient else "통원", hospital, covered, fund, nc, cap, deductible],
                estimate(PLANS[plan], inpatient, hospital, covered, fund, nc, cap, deductible),
            ])
        result = subprocess.run(
            ["node", "tests/silson_local/rules_test.mjs"],
            input=json.dumps(cases), text=True, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node needed for receipt pairing tests")
    def test_receipt_statement_pairing(self):
        result = subprocess.run(
            ["node", "--test", "tests/silson_local/receipt_pair.test.mjs"],
            text=True, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
