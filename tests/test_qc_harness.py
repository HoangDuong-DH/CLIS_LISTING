import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load_qc_harness():
    path = ROOT / "tools" / "qc_harness.py"
    spec = importlib.util.spec_from_file_location("qc_harness", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class QCHarnessTests(unittest.TestCase):
    def setUp(self):
        self.mod = load_qc_harness()
        self.rubric_path = ROOT / "knowledge" / "visual_harness" / "qc_rubric.json"
        self.rubric = json.loads(self.rubric_path.read_text(encoding="utf-8"))
        self.rule = dict(self.rubric["reason_codes"][0])

    def test_canonical_rubric_validates(self):
        self.assertEqual(self.mod.validate_rubric(self.rubric), [])

    def test_truth_failure_outranks_style_failure(self):
        findings = [
            {"reason_code": "R4.AESTHETIC.PROP_CLUTTER", "block_id": "02", "root_lever": "prop_density"},
            {"reason_code": "R1.TRUTH.PRODUCT_COUNT", "block_id": "03", "root_lever": "product_count"},
        ]

        report = self.mod.route_findings(findings, self.rubric)

        self.assertEqual("R1.TRUTH.PRODUCT_COUNT", report["ordered_reason_codes"][0]["reason_code"])
        self.assertEqual("HOLD", report["selected_remedy"]["remedy_id"])

    def test_duplicate_reason_code_is_invalid(self):
        rubric = {"schema_version": "1.0.0", "reason_codes": [self.rule, dict(self.rule)]}

        self.assertTrue(any("duplicate" in error for error in self.mod.validate_rubric(rubric)))

    def test_validate_findings_rejects_malformed_objects(self):
        errors = self.mod.validate_findings([{"block_id": "02"}])

        self.assertTrue(any("reason_code" in error for error in errors))

    def test_malformed_findings_fail_closed_and_report_is_atomic(self):
        with tempfile.TemporaryDirectory() as td:
            report_path = Path(td) / "qc_report.json"

            report = self.mod.route_findings([{"block_id": "02"}], self.rubric)

            self.assertEqual("HOLD", report["selected_remedy"]["remedy_id"])
            self.mod.write_report(report_path, report)

            self.assertEqual(report, json.loads(report_path.read_text(encoding="utf-8")))
            self.assertFalse(any(child.name.startswith("qc_report.json.") for child in report_path.parent.iterdir()))


if __name__ == "__main__":
    unittest.main()
