import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load_sync_module():
    path = ROOT / "tools" / "sync_agent_configs.py"
    spec = importlib.util.spec_from_file_location("sync_agent_configs", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SyncAgentConfigsTests(unittest.TestCase):
    def test_visual_curator_is_generated_for_both_platforms(self):
        mod = load_sync_module()
        self.assertEqual(mod.generate(ROOT, check=False), 0)
        self.assertTrue((ROOT / ".claude" / "agents" / "visual-curator.md").exists())
        self.assertTrue((ROOT / ".codex" / "agents" / "visual-curator.toml").exists())

        agents_text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn(
            '"exemplar / học ảnh mẫu / visual lesson / technique proposal" → agent `visual-curator`',
            agents_text,
        )

    def test_generator_writes_claude_and_codex_from_single_source(self):
        mod = load_sync_module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "agents" / "source").mkdir(parents=True)
            (root / ".claude" / "agents").mkdir(parents=True)
            (root / ".codex" / "agents").mkdir(parents=True)
            source = {
                "agents": [
                    {
                        "name": "render-inspector",
                        "description": "Render inspector",
                        "tools": ["Read", "Grep", "Glob", "Bash", "Write"],
                        "model": "sonnet",
                        "instructions": "Pipeline = NATIVE-COMPOSITE\npack_lint -> render_farm -> preqc_sheet",
                    }
                ]
            }
            (root / "agents" / "source" / "agents.json").write_text(
                json.dumps(source, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

            self.assertEqual(mod.generate(root, check=False), 0)

            claude = (root / ".claude" / "agents" / "render-inspector.md").read_text(encoding="utf-8")
            codex = (root / ".codex" / "agents" / "render-inspector.toml").read_text(encoding="utf-8")
            self.assertIn("pack_lint -> render_farm -> preqc_sheet", claude)
            self.assertIn("pack_lint -> render_farm -> preqc_sheet", codex)
            self.assertIn('name = "render-inspector"', codex)

    def test_check_mode_detects_drift(self):
        mod = load_sync_module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "agents" / "source").mkdir(parents=True)
            (root / ".claude" / "agents").mkdir(parents=True)
            (root / ".codex" / "agents").mkdir(parents=True)
            source = {
                "agents": [
                    {
                        "name": "pack-builder",
                        "description": "Pack builder",
                        "instructions": "POPULATE source_images\npack_lint 0 ERR",
                    }
                ]
            }
            (root / "agents" / "source" / "agents.json").write_text(
                json.dumps(source, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            self.assertEqual(mod.generate(root, check=False), 0)
            (root / ".codex" / "agents" / "pack-builder.toml").write_text("stale", encoding="utf-8")

            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(mod.generate(root, check=True), 1)
            self.assertIn("DRIFT", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
