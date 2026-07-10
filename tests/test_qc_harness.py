import importlib.util
import json
import subprocess
import sys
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

    def build_rubric_without(self, reason_code):
        rubric = json.loads(json.dumps(self.rubric))
        rubric["reason_codes"] = [
            item for item in rubric["reason_codes"] if item["reason_code"] != reason_code
        ]
        return rubric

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

    def test_missing_required_reason_codes_are_reported_in_canonical_order(self):
        rubric = json.loads(json.dumps(self.rubric))
        removed = [
            "R4.AESTHETIC.COMPOSITION",
            "R1.TRUTH.SOURCE_FIDELITY",
            "R4.AESTHETIC.TIER3_WISH",
            "R5.SET_EXPORT.EXPORT_READY",
        ]
        rubric["reason_codes"] = [
            item for item in rubric["reason_codes"] if item["reason_code"] not in removed
        ]

        errors = self.mod.validate_rubric(rubric)
        missing = [error for error in errors if error.startswith("missing required reason_code: ")]

        self.assertEqual(
            [
                "missing required reason_code: R1.TRUTH.SOURCE_FIDELITY",
                "missing required reason_code: R4.AESTHETIC.COMPOSITION",
                "missing required reason_code: R4.AESTHETIC.TIER3_WISH",
                "missing required reason_code: R5.SET_EXPORT.EXPORT_READY",
            ],
            missing,
        )

    def test_missing_required_reason_code_reports_composition(self):
        errors = self.mod.validate_rubric(self.build_rubric_without("R4.AESTHETIC.COMPOSITION"))

        self.assertIn("missing required reason_code: R4.AESTHETIC.COMPOSITION", errors)

    def test_missing_required_reason_code_reports_source_fidelity(self):
        errors = self.mod.validate_rubric(self.build_rubric_without("R1.TRUTH.SOURCE_FIDELITY"))

        self.assertIn("missing required reason_code: R1.TRUTH.SOURCE_FIDELITY", errors)

    def test_missing_required_reason_code_reports_tier3_wish(self):
        errors = self.mod.validate_rubric(self.build_rubric_without("R4.AESTHETIC.TIER3_WISH"))

        self.assertIn("missing required reason_code: R4.AESTHETIC.TIER3_WISH", errors)

    def test_missing_required_reason_code_reports_r5_export(self):
        errors = self.mod.validate_rubric(self.build_rubric_without("R5.SET_EXPORT.EXPORT_READY"))

        self.assertIn("missing required reason_code: R5.SET_EXPORT.EXPORT_READY", errors)

    def test_missing_required_reason_code_reports_remaining_canonical_classes(self):
        required = [
            "R0_READY.CONTRACT.MISSING_INPUTS",
            "R1.TRUTH.PRODUCT_COUNT",
            "R1.TRUTH.COMPLIANCE_CEILING",
            "R2.TEXT_IDENTITY.TEXT_MISMATCH",
            "R3.INTENT.MISLOCKED_INTENT",
            "R4.AESTHETIC.HUMAN_REALISM",
            "R4.AESTHETIC.STYLE",
            "R5.SET_EXPORT.ROLE_MAPPING",
        ]

        for reason_code in required:
            with self.subTest(reason_code=reason_code):
                errors = self.mod.validate_rubric(self.build_rubric_without(reason_code))
                self.assertIn(f"missing required reason_code: {reason_code}", errors)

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

    def test_style_rerender_stays_render_below_attempt_cap(self):
        findings = [{"reason_code": "R4.AESTHETIC.STYLE", "block_id": "02", "root_lever": "lighting"}]

        report = self.mod.route_findings(findings, self.rubric, attempts={"02": 1})

        self.assertEqual("RENDER", report["selected_remedy"]["remedy_id"])
        self.assertEqual("style", report["selected_remedy"]["root_lever"])

    def test_style_rerender_cap_becomes_not_postable(self):
        findings = [{"reason_code": "R4.AESTHETIC.STYLE", "block_id": "02", "root_lever": "lighting"}]

        report = self.mod.route_findings(findings, self.rubric, attempts={"02": 2})

        self.assertEqual("NOT_POSTABLE", report["selected_remedy"]["remedy_id"])
        self.assertEqual("style", report["selected_remedy"]["root_lever"])

    def test_selected_remedy_shape_is_bounded(self):
        findings = [{"reason_code": "R4.AESTHETIC.STYLE", "block_id": "02", "root_lever": "lighting"}]

        report = self.mod.route_findings(findings, self.rubric)

        self.assertEqual(
            {
                "remedy_id",
                "scope",
                "block_id",
                "root_lever",
                "max_attempts",
                "requires_human_gate",
            },
            set(report["selected_remedy"]),
        )
        self.assertEqual(2, report["selected_remedy"]["max_attempts"])

    def test_custom_remedy_override_is_ignored(self):
        findings = [
            {
                "reason_code": "R4.AESTHETIC.STYLE",
                "block_id": "02",
                "root_lever": "lighting",
                "remedy_id": "PASS",
            }
        ]

        report = self.mod.route_findings(findings, self.rubric)

        self.assertEqual("RENDER", report["selected_remedy"]["remedy_id"])
        self.assertEqual("style", report["selected_remedy"]["root_lever"])

    def test_empty_findings_clean_pass_has_no_invented_lever(self):
        report = self.mod.route_findings([], self.rubric)

        self.assertEqual("PASS", report["verdict"])
        self.assertEqual("PASS", report["selected_remedy"]["remedy_id"])
        self.assertIsNone(report["selected_remedy"]["root_lever"])

    def test_tier3_wish_does_not_block(self):
        findings = [{"reason_code": "R4.AESTHETIC.TIER3_WISH", "block_id": "02", "root_lever": "polish"}]

        report = self.mod.route_findings(findings, self.rubric)

        self.assertEqual("PASS", report["verdict"])
        self.assertEqual("BACKLOG", report["selected_remedy"]["remedy_id"])

    def test_validate_cli_accepts_canonical_rubric(self):
        result = subprocess.run(
            [sys.executable, "tools/qc_harness.py", "validate", "--rubric", str(self.rubric_path)],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.returncode, 0, result.stderr)

    def test_route_cli_writes_atomic_qc_report_with_attempt_cap(self):
        with tempfile.TemporaryDirectory() as td:
            report_path = Path(td) / "qc_report.json"

            result = subprocess.run(
                [
                    sys.executable,
                    "tools/qc_harness.py",
                    "route",
                    "--rubric",
                    str(self.rubric_path),
                    "--findings",
                    json.dumps(
                        [
                            {
                                "reason_code": "R4.AESTHETIC.STYLE",
                                "block_id": "02",
                                "root_lever": "lighting",
                            }
                        ]
                    ),
                    "--attempts",
                    json.dumps({"02": 2}),
                    "--out",
                    str(report_path),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual("NOT_POSTABLE", report["selected_remedy"]["remedy_id"])
            self.assertFalse(any(child.name.startswith("qc_report.json.") for child in report_path.parent.iterdir()))

    def test_route_cli_malformed_findings_writes_hold_report_and_returns_nonzero(self):
        with tempfile.TemporaryDirectory() as td:
            report_path = Path(td) / "qc_report.json"

            result = subprocess.run(
                [
                    sys.executable,
                    "tools/qc_harness.py",
                    "route",
                    "--rubric",
                    str(self.rubric_path),
                    "--findings",
                    "{not-json}",
                    "--out",
                    str(report_path),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual("HOLD", report["verdict"])
            self.assertEqual("HOLD", report["selected_remedy"]["remedy_id"])
            self.assertTrue(report["validation_errors"])


if __name__ == "__main__":
    unittest.main()
