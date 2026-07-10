import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load_resolver():
    path = ROOT / "tools" / "resolve_art_direction.py"
    spec = importlib.util.spec_from_file_location("resolve_art_direction", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ResolveArtDirectionTests(unittest.TestCase):
    def sample_block(self):
        return {
            "id": "13",
            "block": "PL-MUI-S1",
            "section": "phanloai",
            "aspect": "1:1",
            "output": "2000x2000",
            "prompt": "Create image block PL-MUI.",
            "negative": "",
            "source_images": [{"file": "OAI HUONG 500ML.png"}],
            "text_zones": [],
            "variants": [],
        }

    def policy_for_effect(self, rule_id, effect, value, ratio=0.2, version="1.1.0"):
        return {
            "schema_version": "1.0",
            "version": version,
            "rules": [
                {
                    "rule_id": rule_id,
                    "state": "ACTIVE",
                    "human_approved": True,
                    "selector": {"section": "phanloai", "archetype": "premium-clean"},
                    "effects": {"effect": effect, "value": value, "ratio": ratio},
                    "evidence_ids": ["o1", "o2"],
                    "technique_ids": ["t-" + value],
                }
            ],
        }

    def test_preserves_marketing_contract_and_adds_art_direction(self):
        mod = load_resolver()
        pack = {
            "listing": "L1",
            "blocks": [
                {
                    "id": "05",
                    "aspect": "3:4",
                    "output": "1536x2048",
                    "prompt": "SCENE: bathroom. Text zones - headline 'ĐÁNH BAY MÙI HÔI'; badges 'Ẩm mốc' / 'Thức ăn' / 'Nhà vệ sinh'.",
                    "negative": "no extra text beyond the quoted strings",
                    "source_images": [{"file": "SA CHANH 300ML.png"}],
                    "variants": [{"delta": "none"}],
                }
            ],
        }

        resolved = mod.resolve_pack(pack)
        block = resolved["blocks"][0]

        self.assertEqual(block["id"], "05")
        self.assertEqual(block["negative"], pack["blocks"][0]["negative"])
        self.assertEqual(block["source_images"], pack["blocks"][0]["source_images"])
        self.assertEqual(block["variants"], pack["blocks"][0]["variants"])
        self.assertIn("ĐÁNH BAY MÙI HÔI", block["prompt"])
        self.assertIn("ART DIRECTION", block["prompt"])
        self.assertEqual(block["art_direction"]["archetype"], "problem-solution")
        self.assertEqual(block["art_direction"]["risk_level"], "MEDIUM_NATIVE_QC")
        self.assertIn("product hero", block["art_direction"]["composition_priority"])

    def test_multi_product_combo_is_flagged_high_risk_without_changing_text(self):
        mod = load_resolver()
        block = {
            "id": "12",
            "aspect": "3:4",
            "output": "1536x2048",
            "prompt": "Text zones - headline 'COMBO 2×500ML — TẶNG 1 CHAI 300ML'; sub '→ Chọn combo tại phân loại'.",
            "negative": "no invented count or size",
            "source_images": [
                {"file": "SA CHANH 500ML.png"},
                {"file": "SA CHANH 500ML.png"},
                {"file": "SA CHANH 300ML.png"},
            ],
            "variants": [],
        }

        resolved = mod.resolve_block(block)

        self.assertIn("COMBO 2×500ML — TẶNG 1 CHAI 300ML", resolved["prompt"])
        self.assertEqual(resolved["art_direction"]["archetype"], "combo-value")
        self.assertEqual(resolved["art_direction"]["risk_level"], "HIGH_NATIVE_FRONT_SWAP_REVIEW")
        self.assertIn("exact product count", resolved["art_direction"]["composition_priority"])

    def test_single_product_scent_word_does_not_become_range_catalog(self):
        mod = load_resolver()
        block = {
            "id": "02",
            "aspect": "1:1",
            "output": "2000x2000",
            "prompt": "Arrange a single lemongrass scent product hero. Text zones - headline 'TINH DẦU THẬT'.",
            "negative": "no invented scent names",
            "source_images": [{"file": "SA CHANH 500ML.png"}],
            "variants": [],
        }

        resolved = mod.resolve_block(block)

        self.assertNotEqual(resolved["art_direction"]["archetype"], "range-catalog")
        self.assertEqual(resolved["art_direction"]["risk_level"], "MEDIUM_NATIVE_QC")

    def test_empty_text_zones_becomes_product_only_no_overlay_contract(self):
        mod = load_resolver()
        block = {
            "id": "13",
            "block": "PL-MUI-S1",
            "section": "phanloai",
            "aspect": "1:1",
            "output": "2000x2000",
            "prompt": "Create image block PL-MUI.",
            "negative": "",
            "source_images": [{"file": "OẢI HƯƠNG 500ML.png"}],
            "text_zones": [],
            "variants": [],
        }

        resolved = mod.resolve_block(block)

        self.assertIn("PRODUCT-ONLY BLOCK", resolved["prompt"])
        self.assertIn("text_zones=[]", resolved["prompt"])
        self.assertIn("no added overlay text", resolved["prompt"])
        self.assertIn("no icons", resolved["prompt"])
        self.assertIn("no logo", resolved["prompt"])
        self.assertIn("only readable words allowed are words already printed on the source product label", resolved["prompt"])
        self.assertEqual(block["negative"], resolved["negative"])
        self.assertIn("no added overlay text", resolved["art_direction"]["execution_negative"])
        self.assertIn(resolved["art_direction"]["execution_negative"], resolved["prompt"])

    def test_source_negative_is_immutable(self):
        mod = load_resolver()
        block = self.sample_block()
        block["negative"] = "source locked negative"

        resolved = mod.resolve_block(block)

        self.assertEqual("source locked negative", resolved["negative"])
        self.assertIn("execution_negative", resolved["art_direction"])
        self.assertIn("no added overlay text", resolved["art_direction"]["execution_negative"])
        self.assertIn("source locked negative", resolved["prompt"])
        self.assertIn(resolved["art_direction"]["execution_negative"], resolved["prompt"])

    def test_active_policy_adds_effect_and_provenance_only(self):
        mod = load_resolver()
        block = self.sample_block()
        policy = {
            "schema_version": "1.0",
            "version": "1.1.0",
            "rules": [
                {
                    "rule_id": "r-props",
                    "state": "ACTIVE",
                    "human_approved": True,
                    "selector": {"section": block["section"], "archetype": "premium-clean"},
                    "effects": {"effect": "prop_density", "value": "low", "ratio": 0.2},
                    "evidence_ids": ["o1", "o2"],
                    "technique_ids": ["t-negative-space"],
                },
                {
                    "rule_id": "r-shadow",
                    "state": "SHADOW",
                    "human_approved": False,
                    "selector": {"section": block["section"], "archetype": "premium-clean"},
                    "effects": {"effect": "background", "value": "soft", "ratio": 0.5},
                    "evidence_ids": ["o3", "o4"],
                    "technique_ids": ["t-shadow"],
                },
            ],
        }

        resolved = mod.resolve_pack({"listing_id": "1", "blocks": [block]}, policy)
        resolved_block = resolved["blocks"][0]
        meta = resolved["art_direction_meta"]

        self.assertEqual(block["negative"], resolved_block["negative"])
        self.assertEqual({"prop_density": {"value": "low", "ratio": 0.2}}, resolved_block["art_direction"]["learned_effects"])
        self.assertEqual(["r-props"], meta["rule_ids"])
        self.assertEqual(["t-negative-space"], meta["technique_ids"])
        self.assertEqual("1.1.0", meta["policy_version"])
        self.assertEqual(mod.canonical_hash(policy), meta["policy_hash"])

    def test_resolve_block_is_idempotent_with_same_policy(self):
        mod = load_resolver()
        block = self.sample_block()
        block["negative"] = "source locked negative"
        policy = self.policy_for_effect("r-low", "prop_density", "low")

        first = mod.resolve_block(block, policy)
        second = mod.resolve_block(first, policy)

        marker = "ART DIRECTION (aesthetic execution; preserve the approved marketing intent):"
        self.assertEqual(first["prompt"], second["prompt"])
        self.assertEqual(1, second["prompt"].count(marker))
        self.assertEqual("source locked negative", second["negative"])
        self.assertEqual({"prop_density": {"value": "low", "ratio": 0.2}}, second["art_direction"]["learned_effects"])

    def test_resolve_pack_refreshes_changed_policy_suffix(self):
        mod = load_resolver()
        block = self.sample_block()
        block["negative"] = "source locked negative"
        old_policy = self.policy_for_effect("r-low", "prop_density", "low", ratio=0.2, version="1.1.0")
        new_policy = self.policy_for_effect("r-high", "prop_density", "high", ratio=0.8, version="1.2.0")

        first = mod.resolve_pack({"listing_id": "1", "blocks": [block]}, old_policy)
        refreshed = mod.resolve_pack(first, new_policy)
        refreshed_block = refreshed["blocks"][0]

        self.assertEqual("source locked negative", refreshed_block["negative"])
        self.assertEqual({"prop_density": {"value": "high", "ratio": 0.8}}, refreshed_block["art_direction"]["learned_effects"])
        self.assertEqual(["r-high"], refreshed["art_direction_meta"]["rule_ids"])
        self.assertEqual(["t-high"], refreshed["art_direction_meta"]["technique_ids"])
        self.assertEqual("1.2.0", refreshed["art_direction_meta"]["policy_version"])
        self.assertIn("prop_density=high", refreshed_block["prompt"])
        self.assertNotIn("prop_density=low", refreshed_block["prompt"])
        self.assertEqual(1, refreshed_block["prompt"].count("ART DIRECTION (aesthetic execution; preserve the approved marketing intent):"))

    def test_policy_schema_version_is_used_when_policy_version_is_absent(self):
        mod = load_resolver()
        policy = {"schema_version": "1.0.0", "rules": []}

        resolved = mod.resolve_pack({"listing_id": "1", "blocks": [self.sample_block()]}, policy)

        self.assertEqual("1.0.0", resolved["art_direction_meta"]["policy_version"])

    def test_phanloai_section_overrides_text_zones_as_product_only(self):
        mod = load_resolver()
        block = {
            "id": "23",
            "block": "PL-C3-2x500g300",
            "section": "phanloai",
            "aspect": "1:1",
            "output": "2000x2000",
            "prompt": "Render these Vietnamese text strings exactly: MUA 2 TẶNG 1; TẶNG 1 CHAI 300ML",
            "negative": "",
            "source_images": [
                {"file": "OẢI HƯƠNG 500ML.png"},
                {"file": "OẢI HƯƠNG 500ML.png"},
                {"file": "OẢI HƯƠNG 300ML.png"},
            ],
            "text_zones": [
                {"zone": "seal1", "string": "MUA 2 TẶNG 1"},
                {"zone": "seal2", "string": "TẶNG 1 CHAI 300ML"},
            ],
            "variants": [],
        }

        resolved = mod.resolve_block(block)

        self.assertIn("PRODUCT-ONLY BLOCK", resolved["prompt"])
        self.assertIn("section=phanloai", resolved["prompt"])
        self.assertIn("ignore earlier overlay/text_zones", resolved["prompt"])
        self.assertIn("show bundle value only through the physical product count", resolved["prompt"])
        self.assertNotIn("AUTHORIZED OVERLAY TEXT ONLY", resolved["prompt"])
        self.assertEqual("", resolved["negative"])
        self.assertIn("no added overlay text", resolved["art_direction"]["execution_negative"])
        self.assertIn(resolved["art_direction"]["execution_negative"], resolved["prompt"])

    def test_nonempty_text_zones_forbid_optional_extra_overlay_text(self):
        mod = load_resolver()
        block = {
            "id": "03",
            "aspect": "1:1",
            "output": "2000x2000",
            "prompt": "Text zones - headline '8 MÙI TINH DẦU'; sub 'Chọn mùi cho không gian của bạn'; optional pill 'THIÊN NHIÊN 100%'.",
            "negative": "no invented scent names",
            "source_images": [{"file": "BẠC HÀ 500ML.png"} for _ in range(5)],
            "text_zones": [
                {"zone": "headline", "string": "8 MÙI TINH DẦU"},
                {"zone": "sub", "string": "Chọn mùi cho không gian của bạn"},
            ],
            "variants": [],
        }

        resolved = mod.resolve_block(block)

        self.assertIn("AUTHORIZED OVERLAY TEXT ONLY", resolved["prompt"])
        self.assertIn('"8 MÙI TINH DẦU"', resolved["prompt"])
        self.assertIn('"Chọn mùi cho không gian của bạn"', resolved["prompt"])
        self.assertIn("omit optional pills, badges, icons, captions, CTAs, logos, or claims not listed above", resolved["prompt"])
        self.assertEqual("no invented scent names", resolved["negative"])
        self.assertIn("no extra overlay text beyond text_zones", resolved["art_direction"]["execution_negative"])
        self.assertIn(resolved["art_direction"]["execution_negative"], resolved["prompt"])

    def test_handheld_product_requires_one_bottle_and_visible_front_label(self):
        mod = load_resolver()
        block = {
            "id": "02",
            "aspect": "1:1",
            "output": "2000x2000",
            "prompt": "A Vietnamese woman holds the room-spray bottle near the sink, mid-spray. Text zones - headline 'CỌ MÃI VẪN HÔI?'.",
            "negative": "",
            "source_images": [{"file": "OẢI HƯƠNG 500ML.png"}],
            "text_zones": [{"zone": "headline", "string": "CỌ MÃI VẪN HÔI?"}],
            "variants": [],
        }

        resolved = mod.resolve_block(block)

        self.assertIn("HANDHELD PRODUCT CONTRACT", resolved["prompt"])
        self.assertIn("exactly one bottle", resolved["prompt"])
        self.assertIn("front label fully visible", resolved["prompt"])
        self.assertIn("no duplicate bottle", resolved["prompt"])

    def test_cli_writes_resolved_pack(self):
        mod = load_resolver()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp = root / "pack_render.json"
            out = root / "pack_render_art.json"
            inp.write_text(
                json.dumps(
                    {
                        "listing": "L1",
                        "blocks": [
                            {
                                "id": "01",
                                "aspect": "1:1",
                                "output": "2000x2000",
                                "prompt": "Text zones - headline 'THƠM PHÒNG TINH DẦU'.",
                                "negative": "",
                                "source_images": [{"file": "SA CHANH 500ML.png"}],
                                "variants": [],
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            rc = mod.main(["--pack", str(inp), "--out", str(out)])

            self.assertEqual(rc, 0)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(data["listing"], "L1")
            self.assertEqual(data["blocks"][0]["art_direction"]["archetype"], "premium-clean")

    def test_cli_policy_conflict_fails_before_writing_output(self):
        mod = load_resolver()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp = root / "pack_render.json"
            policy_path = root / "policy.json"
            out = root / "pack_render_art.json"
            inp.write_text(json.dumps({"listing": "L1", "blocks": [self.sample_block()]}, ensure_ascii=False), encoding="utf-8")
            policy_path.write_text(
                json.dumps(
                    {
                        "schema_version": "1.0",
                        "version": "1.1.0",
                        "rules": [
                            {
                                "rule_id": "r-low",
                                "state": "ACTIVE",
                                "human_approved": True,
                                "selector": {"section": "phanloai", "archetype": "premium-clean"},
                                "effects": {"effect": "prop_density", "value": "low", "ratio": 0.2},
                            },
                            {
                                "rule_id": "r-high",
                                "state": "ACTIVE",
                                "human_approved": True,
                                "selector": {"section": "phanloai", "archetype": "premium-clean"},
                                "effects": {"effect": "prop_density", "value": "high", "ratio": 0.8},
                            },
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            out.write_text("keep me", encoding="utf-8")

            rc = mod.main(["--pack", str(inp), "--out", str(out), "--policy", str(policy_path)])

            self.assertEqual(1, rc)
            self.assertEqual("keep me", out.read_text(encoding="utf-8"))

    def test_standalone_cli_accepts_policy(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp = root / "pack_render.json"
            policy_path = root / "policy.json"
            out = root / "pack_render_art.json"
            inp.write_text(json.dumps({"listing": "L1", "blocks": [self.sample_block()]}, ensure_ascii=False), encoding="utf-8")
            policy_path.write_text(
                json.dumps(
                    {
                        "schema_version": "1.0",
                        "version": "1.1.0",
                        "rules": [
                            {
                                "rule_id": "r-low",
                                "state": "ACTIVE",
                                "human_approved": True,
                                "selector": {"section": "phanloai", "archetype": "premium-clean"},
                                "effects": {"effect": "prop_density", "value": "low", "ratio": 0.2},
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            result = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "tools" / "resolve_art_direction.py"),
                    "--pack",
                    str(inp),
                    "--out",
                    str(out),
                    "--policy",
                    str(policy_path),
                ],
                cwd=ROOT,
                text=True,
                capture_output=True,
            )

            self.assertEqual("", result.stderr)
            self.assertEqual(0, result.returncode)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(["r-low"], data["art_direction_meta"]["rule_ids"])


if __name__ == "__main__":
    unittest.main()
