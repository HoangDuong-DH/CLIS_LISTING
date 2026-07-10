import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
VALID_POLICY_HASH = "a" * 64


def load_pack_lint():
    path = ROOT / "tools" / "pack_lint.py"
    spec = importlib.util.spec_from_file_location("pack_lint", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PackLintTests(unittest.TestCase):
    def write_pack(self, root, block):
        pack = root / "pack.json"
        pack.write_text(
            json.dumps({"listing": "L1", "blocks": [block]}, ensure_ascii=False),
            encoding="utf-8",
        )
        return pack

    def test_empty_source_images_is_error_by_default(self):
        mod = load_pack_lint()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw = root / "raw"
            raw.mkdir()
            pack = self.write_pack(
                root,
                {"id": "01", "prompt": "p", "aspect": "1:1", "output": "2000x2000", "source_images": []},
            )

            errs, warns, blocks = mod.lint_pack(pack, raw)

            self.assertEqual(blocks, 1)
            self.assertTrue(any("source_images RỖNG" in e for e in errs))
            self.assertFalse(warns)

    def test_empty_source_images_can_be_explicitly_allowed(self):
        mod = load_pack_lint()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw = root / "raw"
            raw.mkdir()
            pack = self.write_pack(
                root,
                {"id": "01", "prompt": "p", "aspect": "1:1", "output": "2000x2000", "source_images": []},
            )

            errs, warns, blocks = mod.lint_pack(pack, raw, allow_empty_source=True)

            self.assertEqual(blocks, 1)
            self.assertFalse(errs)
            self.assertTrue(any("source_images RỖNG" in w for w in warns))

    def test_rejects_path_traversal_and_non_object_source_entries(self):
        mod = load_pack_lint()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw = root / "raw"
            raw.mkdir()
            pack = self.write_pack(
                root,
                {
                    "id": "01",
                    "prompt": "p",
                    "aspect": "1:1",
                    "output": "2000x2000",
                    "source_images": [{"file": "../secret.png"}, "not-object"],
                },
            )

            errs, warns, blocks = mod.lint_pack(pack, raw)

            self.assertEqual(blocks, 1)
            self.assertTrue(any("path không hợp lệ" in e for e in errs))
            self.assertTrue(any("source_images item không phải object" in e for e in errs))

    def test_normalized_source_passes(self):
        mod = load_pack_lint()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw = root / "raw"
            raw.mkdir()
            (raw / "OẢI HƯƠNG 500ML.png").write_bytes(b"not checked by lint")
            pack = self.write_pack(
                root,
                {
                    "id": "01",
                    "prompt": "p",
                    "aspect": "1:1",
                    "output": "2000x2000",
                    "source_images": [{"file": "OẢI HƯƠNG 500ML.png"}],
                },
            )

            errs, warns, blocks = mod.lint_pack(pack, raw)

            self.assertEqual(blocks, 1)
            self.assertEqual(errs, [])
            self.assertEqual(warns, [])

    def test_valid_art_direction_meta_and_block_contract_pass(self):
        mod = load_pack_lint()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw = root / "raw"
            raw.mkdir()
            (raw / "source.png").write_bytes(b"raw")
            block = {
                "id": "01",
                "prompt": "p\n\nART DIRECTION: resolved",
                "negative": "locked",
                "aspect": "1:1",
                "output": "2000x2000",
                "source_images": [{"file": "source.png"}],
                "variants": [],
                "art_direction": {
                    "archetype": "premium-clean",
                    "risk_level": "LOW_DECORATIVE_NATIVE",
                    "execution_negative": "no extra text",
                    "learned_effects": {"prop_density": {"value": "low", "ratio": 0.25}},
                    "qc_focus": ["product shape"],
                },
            }
            pack = {
                "listing": "L1",
                "art_direction_meta": {
                    "mode": "append-only aesthetic execution",
                    "policy_version": "1.1.0",
                    "policy_hash": VALID_POLICY_HASH,
                    "rule_ids": ["rule-1"],
                    "technique_ids": ["tech-1"],
                },
                "blocks": [block],
            }
            pack_path = root / "pack.json"
            pack_path.write_text(json.dumps(pack, ensure_ascii=False), encoding="utf-8")

            errs, warns, blocks = mod.lint_pack(pack_path, raw)

            self.assertEqual(1, blocks)
            self.assertEqual([], errs)
            self.assertEqual([], warns)

    def test_generic_resolved_pack_without_policy_is_lintable_with_null_provenance(self):
        mod = load_pack_lint()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw = root / "raw"
            raw.mkdir()
            (raw / "source.png").write_bytes(b"raw")
            pack_path = root / "pack.json"
            pack_path.write_text(
                json.dumps(
                    {
                        "listing": "L1",
                        "art_direction_meta": {
                            "mode": "append-only aesthetic execution",
                            "policy_version": None,
                            "policy_hash": None,
                            "rule_ids": [],
                            "technique_ids": [],
                        },
                        "blocks": [
                            {
                                "id": "01",
                                "prompt": "p\n\nART DIRECTION: resolved",
                                "aspect": "1:1",
                                "output": "2000x2000",
                                "source_images": [{"file": "source.png"}],
                                "variants": [],
                                "art_direction": {"archetype": "premium-clean", "risk_level": "LOW_DECORATIVE_NATIVE"},
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            errs, warns, blocks = mod.lint_pack(pack_path, raw)

            self.assertEqual(1, blocks)
            self.assertEqual([], errs)
            self.assertEqual([], warns)

    def test_legacy_art_direction_meta_without_policy_fields_passes_without_learned_effects(self):
        mod = load_pack_lint()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw = root / "raw"
            raw.mkdir()
            (raw / "source.png").write_bytes(b"raw")
            pack_path = root / "pack.json"
            pack_path.write_text(
                json.dumps(
                    {
                        "listing": "L1",
                        "art_direction_meta": {
                            "resolver": "tools/resolve_art_direction.py",
                            "mode": "append-only aesthetic execution",
                            "contract": "marketing/content/source fields preserved; art_direction appended",
                        },
                        "blocks": [
                            {
                                "id": "01",
                                "prompt": "p\n\nART DIRECTION: resolved",
                                "aspect": "1:1",
                                "output": "2000x2000",
                                "source_images": [{"file": "source.png"}],
                                "variants": [],
                                "art_direction": {
                                    "archetype": "premium-clean",
                                    "risk_level": "LOW_DECORATIVE_NATIVE",
                                    "qc_focus": ["product shape"],
                                },
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            errs, warns, blocks = mod.lint_pack(pack_path, raw)

            self.assertEqual(1, blocks)
            self.assertEqual([], errs)

    def test_partial_policy_provenance_and_rule_ids_without_policy_fail_closed(self):
        mod = load_pack_lint()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw = root / "raw"
            raw.mkdir()
            (raw / "source.png").write_bytes(b"raw")
            pack_path = root / "pack.json"
            pack_path.write_text(
                json.dumps(
                    {
                        "listing": "L1",
                        "art_direction_meta": {
                            "mode": "append-only aesthetic execution",
                            "policy_version": None,
                            "policy_hash": None,
                            "rule_ids": ["rule-1"],
                            "technique_ids": [],
                        },
                        "blocks": [
                            {
                                "id": "01",
                                "prompt": "p",
                                "aspect": "1:1",
                                "output": "2000x2000",
                                "source_images": [{"file": "source.png"}],
                                "variants": [],
                                "art_direction": {"archetype": "premium-clean", "risk_level": "LOW_DECORATIVE_NATIVE"},
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            errs, warns, blocks = mod.lint_pack(pack_path, raw)

            self.assertEqual(1, blocks)
            self.assertTrue(any("policy provenance" in e for e in errs))

    def test_reserved_qc_machine_keys_are_forbidden_but_qc_focus_is_allowed(self):
        mod = load_pack_lint()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw = root / "raw"
            raw.mkdir()
            (raw / "source.png").write_bytes(b"raw")
            pack_path = root / "pack.json"
            pack_path.write_text(
                json.dumps(
                    {
                        "listing": "L1",
                        "qc_report": {"verdict": "PASS"},
                        "blocks": [
                            {
                                "id": "01",
                                "prompt": "p",
                                "aspect": "1:1",
                                "output": "2000x2000",
                                "source_images": [{"file": "source.png"}],
                                "variants": [],
                                "selected_remedy": {"remedy_id": "PASS"},
                                "art_direction": {
                                    "archetype": "premium-clean",
                                    "risk_level": "LOW_DECORATIVE_NATIVE",
                                    "qc_focus": ["allowed render focus"],
                                },
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            errs, warns, blocks = mod.lint_pack(pack_path, raw)

            self.assertEqual(1, blocks)
            self.assertTrue(any("qc_report" in e for e in errs))
            self.assertTrue(any("selected_remedy" in e for e in errs))
            self.assertFalse(any("qc_focus" in e for e in errs))

    def test_actual_current_legacy_art_pack_lints_zero_errors_when_present(self):
        mod = load_pack_lint()
        pack = ROOT / "listings" / "47001955216" / "pack" / "pack_render_art.json"
        raw = ROOT / "listings" / "47001955216" / "raw"
        if not pack.is_file() or not raw.is_dir():
            self.skipTest("current listing 47001955216 pack/raw not present")

        errs, warns, blocks = mod.lint_pack(pack, raw)

        self.assertGreater(blocks, 0)
        self.assertEqual([], errs)

    def test_art_direction_contract_rejects_malformed_meta_effects_and_duplicates(self):
        mod = load_pack_lint()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw = root / "raw"
            raw.mkdir()
            (raw / "source.png").write_bytes(b"raw")
            pack_path = root / "pack.json"
            pack_path.write_text(
                json.dumps(
                    {
                        "listing": "L1",
                        "art_direction_meta": {
                            "mode": "append-only aesthetic execution",
                            "policy_version": "1.1.0",
                            "policy_hash": "not-a-hash",
                            "rule_ids": ["rule-2", "rule-1", "rule-1"],
                            "technique_ids": ["tech-1"],
                        },
                        "blocks": [
                            {
                                "id": "01",
                                "prompt": "p",
                                "aspect": "1:1",
                                "output": "2000x2000",
                                "source_images": [{"file": "source.png"}],
                                "variants": [],
                                "art_direction": {
                                    "archetype": "premium-clean",
                                    "risk_level": "LOW_DECORATIVE_NATIVE",
                                    "learned_effects": {"prop_density": {"value": "low", "ratio": "bad"}},
                                },
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            errs, warns, blocks = mod.lint_pack(pack_path, raw)

            self.assertEqual(1, blocks)
            self.assertTrue(any("policy_hash" in e for e in errs))
            self.assertTrue(any("rule_ids" in e and "sorted unique" in e for e in errs))
            self.assertTrue(any("learned_effects" in e and "ratio" in e for e in errs))

    def test_art_direction_rejects_unresolved_conflicts_and_learned_effect_without_policy(self):
        mod = load_pack_lint()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw = root / "raw"
            raw.mkdir()
            (raw / "source.png").write_bytes(b"raw")
            pack_path = root / "pack.json"
            pack_path.write_text(
                json.dumps(
                    {
                        "listing": "L1",
                        "art_direction_meta": {
                            "mode": "append-only aesthetic execution",
                            "policy_version": None,
                            "policy_hash": None,
                            "rule_ids": [],
                            "technique_ids": [],
                            "conflicts": [{"effect": "prop_density"}],
                        },
                        "blocks": [
                            {
                                "id": "01",
                                "prompt": "p",
                                "aspect": "1:1",
                                "output": "2000x2000",
                                "source_images": [{"file": "source.png"}],
                                "variants": [],
                                "art_direction": {
                                    "archetype": "premium-clean",
                                    "risk_level": "LOW_DECORATIVE_NATIVE",
                                    "learned_effects": {"prop_density": {"value": "low", "ratio": 0.25}},
                                },
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            errs, warns, blocks = mod.lint_pack(pack_path, raw)

            self.assertEqual(1, blocks)
            self.assertTrue(any("unresolved" in e and "conflict" in e for e in errs))
            self.assertTrue(any("learned_effects" in e and "policy provenance" in e for e in errs))

    def test_existing_pack_without_art_direction_remains_compatible(self):
        mod = load_pack_lint()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw = root / "raw"
            raw.mkdir()
            (raw / "source.png").write_bytes(b"raw")
            pack = self.write_pack(
                root,
                {"id": "01", "prompt": "p", "aspect": "1:1", "output": "2000x2000", "source_images": [{"file": "source.png"}]},
            )

            errs, warns, blocks = mod.lint_pack(pack, raw)

            self.assertEqual(1, blocks)
            self.assertEqual([], errs)
            self.assertEqual([], warns)


if __name__ == "__main__":
    unittest.main()
