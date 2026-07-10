import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load_visual_harness():
    path = ROOT / "tools" / "visual_harness.py"
    spec = importlib.util.spec_from_file_location("visual_harness", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class VisualHarnessTests(unittest.TestCase):
    def setUp(self):
        self.mod = load_visual_harness()

    def test_canonical_hash_is_key_order_independent(self):
        self.assertEqual(
            self.mod.canonical_hash({"b": 2, "a": 1}),
            self.mod.canonical_hash({"a": 1, "b": 2}),
        )

    def test_load_json_reads_utf8_object(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "sample.json"
            expected = {"schema_version": "1.0.0", "note": "quan sat"}
            path.write_text(json.dumps(expected, ensure_ascii=False), encoding="utf-8")

            self.assertEqual(self.mod.load_json(path), expected)

    def test_exemplars_validator_requires_list(self):
        errors = self.mod.validate_exemplars({"schema_version": "1.0.0", "exemplars": {}})

        self.assertTrue(any("exemplars must be a list" in e for e in errors))

    def test_observations_validator_requires_list(self):
        errors = self.mod.validate_observations({"schema_version": "1.0.0", "observations": {}})

        self.assertTrue(any("observations must be a list" in e for e in errors))

    def test_techniques_validator_requires_list(self):
        errors = self.mod.validate_techniques({"schema_version": "1.0.0", "techniques": {}})

        self.assertTrue(any("techniques must be a list" in e for e in errors))

    def test_policy_rejects_forbidden_selector_and_multiple_effects(self):
        policy = {
            "schema_version": "1.0.0",
            "rules": [
                {
                    "rule_id": "r1",
                    "state": "ACTIVE",
                    "selector": {"brand": "x"},
                    "effects": {
                        "product_occupancy": "large",
                        "prop_density": "low",
                    },
                    "evidence_ids": ["obs-1", "obs-2"],
                    "human_approved": True,
                }
            ],
        }

        errors = self.mod.validate_policy(policy)

        self.assertTrue(any("forbidden selector" in e for e in errors))
        self.assertTrue(any("exactly one effect" in e for e in errors))

    def test_policy_active_requires_human_approval(self):
        policy = {
            "schema_version": "1.0.0",
            "rules": [
                {
                    "rule_id": "r1",
                    "state": "ACTIVE",
                    "selector": {"technique_id": "t1"},
                    "effects": {"product_occupancy": "large"},
                    "evidence_ids": ["obs-1"],
                    "human_approved": False,
                }
            ],
        }

        errors = self.mod.validate_policy(policy)

        self.assertTrue(any("ACTIVE requires human_approved=true" in e for e in errors))

    def test_canonical_knowledge_files_validate(self):
        mod = self.mod
        exemplars = mod.load_json(ROOT / "knowledge" / "visual_harness" / "exemplars.json")
        observations = mod.load_json(ROOT / "knowledge" / "visual_harness" / "observations.json")
        techniques = mod.load_json(ROOT / "knowledge" / "visual_harness" / "techniques.json")
        policy = mod.load_json(ROOT / "knowledge" / "visual_harness" / "policy.json")

        self.assertEqual(mod.validate_exemplars(exemplars), [])
        self.assertEqual(mod.validate_observations(observations), [])
        self.assertEqual(mod.validate_techniques(techniques), [])
        self.assertEqual(mod.validate_policy(policy), [])


if __name__ == "__main__":
    unittest.main()
