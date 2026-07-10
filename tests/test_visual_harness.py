import importlib.util
import hashlib
import json
import os
import subprocess
import sys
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
            expected = {"schema_version": "1.0.0", "note": "quan s\u00e1t ti\u1ebfng Vi\u1ec7t"}
            path.write_text(json.dumps(expected, ensure_ascii=False), encoding="utf-8")

            self.assertEqual(self.mod.load_json(path), expected)

    def test_load_policy_none_returns_none(self):
        self.assertIsNone(self.mod.load_policy(None))

    def test_load_policy_missing_path_raises_filenotfounderror(self):
        missing = ROOT / "knowledge" / "visual_harness" / "does-not-exist.json"

        with self.assertRaises(FileNotFoundError):
            self.mod.load_policy(missing)

    def test_load_policy_invalid_json_or_schema_raises_valueerror(self):
        with tempfile.TemporaryDirectory() as td:
            invalid_json = Path(td) / "invalid.json"
            invalid_json.write_text("{not json}", encoding="utf-8")

            with self.assertRaises(ValueError):
                self.mod.load_policy(invalid_json)

            invalid_schema = Path(td) / "invalid-schema.json"
            invalid_schema.write_text(
                json.dumps(
                    {
                        "schema_version": "1.0.0",
                        "rules": [
                            {
                                "rule_id": "r1",
                                "state": "ACTIVE",
                                "selector": {"technique_id": "t1"},
                                "effects": {"effect": "prop_density", "value": "low"},
                                "evidence_ids": ["obs-1"],
                                "human_approved": True,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )

            with self.assertRaises(ValueError):
                self.mod.load_policy(invalid_schema)

    def test_exemplars_validator_requires_list(self):
        errors = self.mod.validate_exemplars({"schema_version": "1.0.0", "exemplars": {}})

        self.assertTrue(any("exemplars must be a list" in e for e in errors))

    def test_observations_validator_requires_list(self):
        errors = self.mod.validate_observations({"schema_version": "1.0.0", "observations": {}})

        self.assertTrue(any("observations must be a list" in e for e in errors))

    def test_techniques_validator_requires_list(self):
        errors = self.mod.validate_techniques({"schema_version": "1.0.0", "techniques": {}})

        self.assertTrue(any("techniques must be a list" in e for e in errors))

    def test_policy_rejects_forbidden_selector_and_unknown_effect_keys(self):
        policy = {
            "schema_version": "1.0.0",
            "rules": [
                {
                    "rule_id": "r1",
                    "state": "ACTIVE",
                    "selector": {"brand": "x"},
                    "effects": {
                        "effect": "prop_density",
                        "value": "low",
                        "ratio": 0.5,
                        "unexpected": "x",
                    },
                    "evidence_ids": ["obs-1", "obs-2"],
                    "human_approved": True,
                }
            ],
        }

        errors = self.mod.validate_policy(policy)

        self.assertTrue(any("forbidden selector" in e for e in errors))
        self.assertTrue(any("unknown effect keys" in e for e in errors))

    def test_policy_accepts_typed_effect_schema(self):
        policy = {
            "schema_version": "1.0.0",
            "rules": [
                {
                    "rule_id": "r1",
                    "state": "ACTIVE",
                    "selector": {"technique_id": "t1"},
                    "effects": {"effect": "prop_density", "value": "low", "ratio": 0.5},
                    "evidence_ids": ["obs-1"],
                    "human_approved": True,
                }
            ],
        }

        self.assertEqual(self.mod.validate_policy(policy), [])

    def test_policy_rejects_invalid_typed_effect_schema(self):
        policy = {
            "schema_version": "1.0.0",
            "rules": [
                {
                    "rule_id": "r1",
                    "state": "ACTIVE",
                    "selector": {"technique_id": "t1"},
                    "effects": {
                        "effect": "",
                        "value": "low",
                        "ratio": True,
                    },
                    "evidence_ids": ["obs-1"],
                    "human_approved": True,
                }
            ],
        }

        errors = self.mod.validate_policy(policy)

        self.assertTrue(any("effect must be a nonempty string" in e for e in errors))
        self.assertTrue(any("ratio must be a number" in e for e in errors))

    def test_policy_active_requires_human_approval(self):
        policy = {
            "schema_version": "1.0.0",
            "rules": [
                {
                    "rule_id": "r1",
                    "state": "ACTIVE",
                    "selector": {"technique_id": "t1"},
                    "effects": {"effect": "prop_density", "value": "low", "ratio": 0.5},
                    "evidence_ids": ["obs-1"],
                    "human_approved": False,
                }
            ],
        }

        errors = self.mod.validate_policy(policy)

        self.assertTrue(any("ACTIVE requires human_approved=true" in e for e in errors))

    def test_select_active_rules_requires_valid_active_human_approved_exact_match_and_sorted_rule_ids(self):
        policy = {
            "schema_version": "1.0.0",
            "rules": [
                {
                    "rule_id": "b",
                    "state": "ACTIVE",
                    "selector": {"section": "gallery", "surface": "front"},
                    "effects": {"effect": "prop_density", "value": "low", "ratio": 0.5},
                    "evidence_ids": ["o1", "o2"],
                    "human_approved": True,
                },
                {
                    "rule_id": "a",
                    "state": "ACTIVE",
                    "selector": {"section": "gallery"},
                    "effects": {"effect": "camera", "value": "frontal", "ratio": 1},
                    "evidence_ids": ["o1", "o2"],
                    "human_approved": True,
                },
                {
                    "rule_id": "c",
                    "state": "SHADOW",
                    "selector": {"section": "gallery"},
                    "effects": {"effect": "lighting", "value": "soft", "ratio": 0.2},
                    "evidence_ids": ["o1", "o2"],
                    "human_approved": False,
                },
                {
                    "rule_id": "d",
                    "state": "ACTIVE",
                    "selector": {"section": "gallery", "surface": "back"},
                    "effects": {"effect": "spacing", "value": "wide", "ratio": 0.7},
                    "evidence_ids": ["o1", "o2"],
                    "human_approved": True,
                },
            ],
        }

        selected = self.mod.select_active_rules(policy, {"section": "gallery", "surface": "front"})

        self.assertEqual(["a", "b"], [rule["rule_id"] for rule in selected])

    def test_select_active_rules_fails_closed_on_invalid_policy(self):
        policy = {
            "schema_version": "1.0.0",
            "rules": [
                {
                    "rule_id": "bad",
                    "state": "ACTIVE",
                    "selector": {"brand": "x"},
                    "effects": {"effect": "prop_density", "value": "low", "ratio": 0.5},
                    "evidence_ids": ["o1", "o2"],
                    "human_approved": True,
                }
            ],
        }

        with self.assertRaises(ValueError):
            self.mod.select_active_rules(policy, {"section": "gallery"})

    def test_compile_effects_allows_identical_values_and_sorts_rule_ids(self):
        effects, conflicts = self.mod.compile_effects(
            [
                {
                    "rule_id": "b",
                    "effects": {"effect": "prop_density", "value": "low", "ratio": 0.5},
                },
                {
                    "rule_id": "a",
                    "effects": {"effect": "prop_density", "value": "low", "ratio": 0.5},
                },
            ]
        )

        self.assertEqual(
            {"prop_density": {"value": "low", "ratio": 0.5}},
            effects,
        )
        self.assertEqual([], conflicts)

    def test_compile_effects_returns_deterministic_conflict_when_values_differ(self):
        effects, conflicts = self.mod.compile_effects(
            [
                {
                    "rule_id": "b",
                    "effects": {"effect": "prop_density", "value": "medium", "ratio": 0.5},
                },
                {
                    "rule_id": "a",
                    "effects": {"effect": "prop_density", "value": "low", "ratio": 0.5},
                },
            ]
        )

        self.assertEqual({}, effects)
        self.assertEqual(1, len(conflicts))
        self.assertEqual("prop_density", conflicts[0]["effect"])
        self.assertEqual(["a", "b"], conflicts[0]["rule_ids"])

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

    def test_same_root_incident_counts_once(self):
        a = {"listing_id": "1", "block_id": "02", "source_hash": "s", "root_incident": "x"}
        b = dict(a, output_hash="different")

        self.assertEqual(
            self.mod.independent_trace_key(a),
            self.mod.independent_trace_key(b),
        )

    def test_intake_hashes_existing_image_and_rejects_duplicate_id(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            image = root / "good.png"
            image.write_bytes(b"png-fixture")
            registry = {"schema_version": "1.0.0", "exemplars": []}
            record = {
                "exemplar_id": "ex-1",
                "kind": "POSITIVE",
                "image_path": "good.png",
                "context": {"section": "gallery"},
                "allowed_transfer": ["lighting"],
                "scrub_status": {"identity": "NON_TRANSFERABLE"},
            }

            updated = self.mod.intake_exemplar(registry, record, root)

            self.assertEqual(
                hashlib.sha256(b"png-fixture").hexdigest(),
                updated["exemplars"][0]["file_hash"],
            )

            with self.assertRaisesRegex(ValueError, "duplicate exemplar_id"):
                self.mod.intake_exemplar(updated, record, root)

    def test_append_observation_rejects_duplicate_id(self):
        store = {"schema_version": "1.0.0", "observations": [{"observation_id": "o1"}]}

        updated = self.mod.append_observation(store, {"observation_id": "o2"})

        self.assertEqual([{"observation_id": "o1"}, {"observation_id": "o2"}], updated["observations"])

        with self.assertRaisesRegex(ValueError, "duplicate observation_id"):
            self.mod.append_observation(updated, {"observation_id": "o2"})

    def test_active_requires_two_independent_traces_and_human_approval(self):
        policy = {
            "schema_version": "1.0.0",
            "rules": [
                {
                    "rule_id": "r1",
                    "state": "CANDIDATE",
                    "selector": {"section": "gallery"},
                    "effects": {"effect": "prop_density", "value": "low", "ratio": 0.5},
                    "evidence_ids": ["o1", "o2"],
                    "human_approved": False,
                }
            ],
        }
        observations = {
            "observations": [
                {
                    "observation_id": "o1",
                    "listing_id": "1",
                    "block_id": "02",
                    "source_hash": "a",
                    "root_incident": "props",
                },
                {
                    "observation_id": "o2",
                    "listing_id": "2",
                    "block_id": "02",
                    "source_hash": "b",
                    "root_incident": "props",
                },
            ]
        }

        with self.assertRaisesRegex(ValueError, "human approval"):
            self.mod.promote_rule(policy, "r1", observations, "ACTIVE")

    def test_validate_policy_evidence_rejects_non_independent_active_evidence(self):
        policy = {
            "schema_version": "1.0.0",
            "rules": [
                {
                    "rule_id": "r1",
                    "state": "ACTIVE",
                    "selector": {"technique_id": "t1"},
                    "effects": {"effect": "prop_density", "value": "low", "ratio": 0.5},
                    "evidence_ids": ["o1", "o2"],
                    "human_approved": True,
                }
            ],
        }
        observations = {
            "observations": [
                {
                    "observation_id": "o1",
                    "listing_id": "1",
                    "block_id": "02",
                    "source_hash": "a",
                    "root_incident": "props",
                },
                {
                    "observation_id": "o2",
                    "listing_id": "1",
                    "block_id": "02",
                    "source_hash": "a",
                    "root_incident": "props",
                },
            ]
        }

        errors = self.mod.validate_policy_evidence(policy, observations)

        self.assertTrue(any("independent traces" in error for error in errors))

    def test_validate_cli_rejects_active_with_insufficient_evidence(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "exemplars.json").write_text(
                json.dumps({"schema_version": "1.0.0", "exemplars": []}),
                encoding="utf-8",
            )
            (root / "observations.json").write_text(
                json.dumps(
                    {
                        "schema_version": "1.0.0",
                        "observations": [
                            {
                                "observation_id": "o1",
                                "listing_id": "1",
                                "block_id": "02",
                                "source_hash": "a",
                                "root_incident": "props",
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            (root / "techniques.json").write_text(
                json.dumps({"schema_version": "1.0.0", "techniques": []}),
                encoding="utf-8",
            )
            (root / "policy.json").write_text(
                json.dumps(
                    {
                        "schema_version": "1.0.0",
                        "rules": [
                            {
                                "rule_id": "r1",
                                "state": "ACTIVE",
                                "selector": {"technique_id": "t1"},
                                "effects": {"effect": "prop_density", "value": "low", "ratio": 0.5},
                                "evidence_ids": ["o1", "o2"],
                                "human_approved": True,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )

            result = subprocess.run(
                [sys.executable, "tools/visual_harness.py", "validate", "--root", str(root)],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("policy evidence", result.stderr)

    def test_validate_cli_rejects_active_with_non_independent_evidence(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "exemplars.json").write_text(
                json.dumps({"schema_version": "1.0.0", "exemplars": []}),
                encoding="utf-8",
            )
            (root / "observations.json").write_text(
                json.dumps(
                    {
                        "schema_version": "1.0.0",
                        "observations": [
                            {
                                "observation_id": "o1",
                                "listing_id": "1",
                                "block_id": "02",
                                "source_hash": "a",
                                "root_incident": "props",
                            },
                            {
                                "observation_id": "o2",
                                "listing_id": "1",
                                "block_id": "02",
                                "source_hash": "a",
                                "root_incident": "props",
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            (root / "techniques.json").write_text(
                json.dumps({"schema_version": "1.0.0", "techniques": []}),
                encoding="utf-8",
            )
            (root / "policy.json").write_text(
                json.dumps(
                    {
                        "schema_version": "1.0.0",
                        "rules": [
                            {
                                "rule_id": "r1",
                                "state": "ACTIVE",
                                "selector": {"technique_id": "t1"},
                                "effects": {"effect": "prop_density", "value": "low", "ratio": 0.5},
                                "evidence_ids": ["o1", "o2"],
                                "human_approved": True,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )

            result = subprocess.run(
                [sys.executable, "tools/visual_harness.py", "validate", "--root", str(root)],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("independent traces", result.stderr)

    def test_intake_rejects_path_traversal_outside_root(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            outside = root.parent / "outside.png"
            outside.write_bytes(b"outside")
            registry = {"schema_version": "1.0.0", "exemplars": []}
            record = {
                "exemplar_id": "ex-1",
                "kind": "POSITIVE",
                "image_path": "../outside.png",
                "context": {"section": "gallery"},
                "allowed_transfer": ["lighting"],
                "scrub_status": {"identity": "NON_TRANSFERABLE"},
            }

            with self.assertRaisesRegex(ValueError, "exemplar image must exist under root"):
                self.mod.intake_exemplar(registry, record, root)

    def test_promote_rejects_malformed_effects(self):
        policy = {
            "schema_version": "1.0.0",
            "rules": [
                {
                    "rule_id": "r1",
                    "state": "CANDIDATE",
                    "selector": {"technique_id": "t1"},
                    "effects": {"prop_density": "low"},
                    "evidence_ids": ["o1", "o2"],
                    "human_approved": False,
                }
            ],
        }
        observations = {
            "observations": [
                {
                    "observation_id": "o1",
                    "listing_id": "1",
                    "block_id": "02",
                    "source_hash": "a",
                    "root_incident": "props",
                },
                {
                    "observation_id": "o2",
                    "listing_id": "2",
                    "block_id": "02",
                    "source_hash": "b",
                    "root_incident": "props",
                },
            ]
        }

        with self.assertRaisesRegex(ValueError, "unknown effect keys"):
            self.mod.promote_rule(policy, "r1", observations, "SHADOW")

    def test_write_json_atomic_replaces_existing_file_without_temp_residue(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            target = root / "out.json"
            target.write_text(json.dumps({"old": True}), encoding="utf-8")

            self.mod.write_json_atomic(target, {"new": True})

            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), {"new": True})
            self.assertFalse(any(child.name.startswith(target.name + ".") for child in root.iterdir()))

    def test_validate_cli_succeeds_for_canonical_root(self):
        result = subprocess.run(
            [sys.executable, "tools/visual_harness.py", "validate", "--root", "knowledge/visual_harness"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.returncode, 0)

    def write_visual_root(self, root):
        (root / "exemplars.json").write_text(
            json.dumps({"schema_version": "1.0.0", "exemplars": []}),
            encoding="utf-8",
        )
        (root / "observations.json").write_text(
            json.dumps(
                {
                    "schema_version": "1.0.0",
                    "observations": [
                        {
                            "observation_id": "o1",
                            "listing_id": "1",
                            "block_id": "02",
                            "source_hash": "a",
                            "root_incident": "props",
                        },
                        {
                            "observation_id": "o2",
                            "listing_id": "2",
                            "block_id": "02",
                            "source_hash": "b",
                            "root_incident": "props",
                        },
                    ],
                }
            ),
            encoding="utf-8",
        )
        (root / "techniques.json").write_text(
            json.dumps({"schema_version": "1.0.0", "techniques": []}),
            encoding="utf-8",
        )
        (root / "policy.json").write_text(
            json.dumps(
                {
                    "schema_version": "1.0.0",
                    "rules": [
                        {
                            "rule_id": "r1",
                            "state": "SHADOW",
                            "selector": {"technique_id": "t1"},
                            "effects": {"effect": "prop_density", "value": "low", "ratio": 0.5},
                            "evidence_ids": ["o1", "o2"],
                            "human_approved": False,
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )

    def test_intake_cli_hashes_image_and_writes_exemplars_atomically(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.write_visual_root(root)
            image_root = root / "images"
            image_root.mkdir()
            (image_root / "good.png").write_bytes(b"png-fixture")
            record = {
                "exemplar_id": "ex-1",
                "kind": "POSITIVE",
                "image_path": "good.png",
                "context": {"section": "gallery"},
                "allowed_transfer": ["lighting"],
                "scrub_status": {"identity": "NON_TRANSFERABLE"},
            }

            result = subprocess.run(
                [
                    sys.executable,
                    "tools/visual_harness.py",
                    "intake",
                    "--root",
                    str(root),
                    "--record",
                    json.dumps(record),
                    "--image-root",
                    str(image_root),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads((root / "exemplars.json").read_text(encoding="utf-8"))
            self.assertEqual("ex-1", data["exemplars"][0]["exemplar_id"])
            self.assertEqual(hashlib.sha256(b"png-fixture").hexdigest(), data["exemplars"][0]["file_hash"])
            self.assertFalse(any(child.name.startswith("exemplars.json.") for child in root.iterdir()))

    def test_observe_cli_appends_observation_atomically(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.write_visual_root(root)
            record = {
                "observation_id": "o3",
                "listing_id": "3",
                "block_id": "04",
                "source_hash": "c",
                "root_incident": "lighting",
            }

            result = subprocess.run(
                [
                    sys.executable,
                    "tools/visual_harness.py",
                    "observe",
                    "--root",
                    str(root),
                    "--record",
                    json.dumps(record),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads((root / "observations.json").read_text(encoding="utf-8"))
            self.assertEqual(["o1", "o2", "o3"], [item["observation_id"] for item in data["observations"]])
            self.assertFalse(any(child.name.startswith("observations.json.") for child in root.iterdir()))

    def test_promote_cli_requires_human_active_approval_and_preserves_policy_on_error(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.write_visual_root(root)
            before = (root / "policy.json").read_bytes()

            result = subprocess.run(
                [
                    sys.executable,
                    "tools/visual_harness.py",
                    "promote",
                    "--root",
                    str(root),
                    "--rule-id",
                    "r1",
                    "--state",
                    "ACTIVE",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("human approval", result.stderr)
            self.assertEqual(before, (root / "policy.json").read_bytes())
            self.assertFalse(any(child.name.startswith("policy.json.") for child in root.iterdir()))

    def test_promote_cli_activates_only_with_approval(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.write_visual_root(root)

            result = subprocess.run(
                [
                    sys.executable,
                    "tools/visual_harness.py",
                    "promote",
                    "--root",
                    str(root),
                    "--rule-id",
                    "r1",
                    "--state",
                    "ACTIVE",
                    "--approve-active",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            policy = json.loads((root / "policy.json").read_text(encoding="utf-8"))
            self.assertEqual("ACTIVE", policy["rules"][0]["state"])
            self.assertIs(policy["rules"][0]["human_approved"], True)


if __name__ == "__main__":
    unittest.main()
