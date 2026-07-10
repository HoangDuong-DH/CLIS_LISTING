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
    def test_visual_curator_contains_semantic_guardrails_in_source_and_mirrors(self):
        source = json.loads((ROOT / "agents" / "source" / "agents.json").read_text(encoding="utf-8"))
        visual_curator = next(agent for agent in source["agents"] if agent["name"] == "visual-curator")
        canonical_text = "\n".join(visual_curator.get("instructions", []))
        claude = (ROOT / ".claude" / "agents" / "visual-curator.md").read_text(encoding="utf-8")
        codex = (ROOT / ".codex" / "agents" / "visual-curator.toml").read_text(encoding="utf-8")

        for text in (canonical_text, claude, codex):
            self.assertIn("typed observations", text)
            self.assertIn("technique proposals", text)
            self.assertIn("Scrub identity fields", text)
            self.assertIn("commercial fields", text)
            self.assertIn("co hai independent traces", text)
            self.assertIn("policy activation", text)
            self.assertIn("locked knowledge edit", text)
            self.assertIn("production render", text)
            self.assertIn("human approval", text)

        agents_text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn(
            '"exemplar / học ảnh mẫu / visual lesson / technique proposal" → agent `visual-curator`',
            agents_text,
        )

    def test_generate_removes_orphan_managed_files_and_check_returns_clean(self):
        mod = load_sync_module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "agents" / "source").mkdir(parents=True)
            (root / ".claude" / "agents").mkdir(parents=True)
            (root / ".codex" / "agents").mkdir(parents=True)
            source = {
                "agents": [
                    {
                        "name": "visual-curator",
                        "description": "Visual curator",
                        "tools": ["Read", "Grep", "Glob"],
                        "instructions": [
                            "typed observations",
                            "technique proposals",
                            "Scrub identity fields",
                            "commercial fields",
                            "two independent traces",
                            "policy activation",
                            "locked knowledge edit",
                            "production render",
                            "human approval",
                        ],
                    }
                ]
            }
            (root / "agents" / "source" / "agents.json").write_text(
                json.dumps(source, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            (root / ".claude" / "agents" / "visual-curator.md").write_text("fresh", encoding="utf-8")
            (root / ".codex" / "agents" / "visual-curator.toml").write_text("fresh", encoding="utf-8")
            (root / ".claude" / "agents" / "stale.md").write_text("stale", encoding="utf-8")
            (root / ".codex" / "agents" / "stale.toml").write_text("stale", encoding="utf-8")
            (root / ".claude" / "agents" / "keep.txt").write_text("keep", encoding="utf-8")

            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(mod.generate(root, check=True), 1)
            self.assertIn("DRIFT", buf.getvalue())
            self.assertIn(str(root / ".claude" / "agents" / "stale.md"), buf.getvalue())
            self.assertIn(str(root / ".codex" / "agents" / "stale.toml"), buf.getvalue())

            self.assertEqual(mod.generate(root, check=False), 0)
            self.assertFalse((root / ".claude" / "agents" / "stale.md").exists())
            self.assertFalse((root / ".codex" / "agents" / "stale.toml").exists())
            self.assertTrue((root / ".claude" / "agents" / "keep.txt").exists())

            claude_names = {path.stem for path in (root / ".claude" / "agents").glob("*.md")}
            codex_names = {path.stem for path in (root / ".codex" / "agents").glob("*.toml")}
            self.assertEqual({"visual-curator"}, claude_names)
            self.assertEqual({"visual-curator"}, codex_names)

            self.assertEqual(mod.generate(root, check=True), 0)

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
