import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load_tool(name):
    path = ROOT / "tools" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def canonical_bytes(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


class AdaptiveHarnessIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.resolver = load_tool("resolve_art_direction")
        self.linter = load_tool("pack_lint")
        self.farm = load_tool("render_farm")
        self.qc = load_tool("qc_harness")
        self.rubric = json.loads((ROOT / "knowledge" / "visual_harness" / "qc_rubric.json").read_text(encoding="utf-8"))

    def pack(self):
        return {
            "listing": "L1",
            "blocks": [
                {
                    "id": "01",
                    "section": "phanloai",
                    "aspect": "1:1",
                    "output": "2000x2000",
                    "prompt": "Create a clean product-only marketplace image.",
                    "negative": "source locked negative",
                    "source_images": [{"file": "source.png"}],
                    "text_zones": [],
                    "variants": [{"delta": "none"}],
                }
            ],
        }

    def policy(self):
        return {
            "schema_version": "1.0.0",
            "version": "1.1.0",
            "rules": [
                {
                    "rule_id": "rule-1",
                    "state": "ACTIVE",
                    "human_approved": True,
                    "selector": {"section": "phanloai", "archetype": "premium-clean"},
                    "effects": {"effect": "prop_density", "value": "low", "ratio": 0.25},
                    "evidence_ids": ["obs-1", "obs-2"],
                    "technique_ids": ["tech-1"],
                }
            ],
        }

    def write_pack(self, path, pack):
        path.write_bytes(canonical_bytes(pack))
        return path

    def test_policy_resolve_lint_qc_identity_pipeline(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw = root / "raw"
            out = root / "out"
            raw.mkdir()
            out.mkdir()
            (raw / "source.png").write_bytes(b"raw source bytes")
            pack_path = root / "pack_render_art.json"
            pack_path_again = root / "pack_render_art_again.json"

            source_pack = self.pack()
            source_block = source_pack["blocks"][0]
            resolved = self.resolver.resolve_pack(source_pack, self.policy())
            resolved_again = self.resolver.resolve_pack(source_pack, self.policy())
            resolved_block = resolved["blocks"][0]

            for key in ("negative", "source_images", "variants", "aspect", "output"):
                self.assertEqual(source_block[key], resolved_block[key])
            self.assertTrue(resolved_block["prompt"].startswith(source_block["prompt"]))
            self.assertIn("ART DIRECTION", resolved_block["prompt"])
            self.assertEqual(["rule-1"], resolved["art_direction_meta"]["rule_ids"])
            self.assertEqual(["tech-1"], resolved["art_direction_meta"]["technique_ids"])

            self.write_pack(pack_path, resolved)
            self.write_pack(pack_path_again, resolved_again)
            self.assertEqual(pack_path.read_bytes(), pack_path_again.read_bytes())

            errors, warnings, count = self.linter.lint_pack(pack_path, raw)
            self.assertEqual([], errors)
            self.assertEqual([], warnings)
            self.assertEqual(1, count)

            first_tasks = self.farm.tasks_from_pack(str(pack_path), str(raw), str(out))
            second_tasks = self.farm.tasks_from_pack(str(pack_path_again), str(raw), str(out))
            self.farm.bind_task_identities(first_tasks, backend_hash="backend", template_hash="template", model_id="gpt-image-2")
            self.farm.bind_task_identities(second_tasks, backend_hash="backend", template_hash="template", model_id="gpt-image-2")
            self.assertEqual(1, len(first_tasks))
            self.assertEqual(first_tasks[0]["identity"], second_tasks[0]["identity"])
            self.assertEqual(resolved["art_direction_meta"]["policy_hash"], first_tasks[0]["identity"]["policy_hash"])

            qc_report = self.qc.route_findings([], self.rubric)
            self.assertEqual("PASS", qc_report["verdict"])
            self.assertNotIn("qc_report", resolved)
            self.assertNotIn("qc_report", first_tasks[0])
            identity_before = dict(first_tasks[0]["identity"])
            qc_report = self.qc.route_findings(
                [{"reason_code": "R4.AESTHETIC.STYLE", "block_id": "01", "root_lever": "style"}],
                self.rubric,
            )
            self.assertEqual("RENDER", qc_report["selected_remedy"]["remedy_id"])
            self.assertEqual(identity_before, first_tasks[0]["identity"])


if __name__ == "__main__":
    unittest.main()
