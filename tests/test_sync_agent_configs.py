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
    def test_qc_agents_require_machine_report_and_bounded_action(self):
        source = json.loads((ROOT / "agents" / "source" / "agents.json").read_text(encoding="utf-8"))
        by_name = {agent["name"]: agent for agent in source["agents"]}

        render_contract = "\n".join(by_name["render-inspector"]["instructions"])
        qc_contract = "\n".join(by_name["qc-judge"]["instructions"])

        self.assertIn("PRE-QC readiness report", render_contract)
        self.assertIn("draft findings", render_contract)
        self.assertIn("highest-severity", render_contract)
        self.assertIn("two rerender cap", render_contract)
        self.assertIn("TIER3_WISH", render_contract)

        self.assertIn("qc/qc_report.json", qc_contract)
        self.assertIn("does not trust/consume render history or PRE-QC verdict commentary", qc_contract)
        self.assertIn("resolved intent/qc_focus", qc_contract)
        self.assertIn("R0-R5", qc_contract)
        self.assertIn("truth/compliance/text kill precedence", qc_contract)
        self.assertIn("one selected remedy", qc_contract)
        self.assertIn("fixed remedy taxonomy", qc_contract)
        self.assertIn("malformed report = HOLD", qc_contract)
        self.assertIn("no custom LLM remedy", qc_contract)

        for rel in (
            ".claude/agents/render-inspector.md",
            ".codex/agents/render-inspector.toml",
        ):
            mirror = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("PRE-QC readiness report", mirror)
            self.assertIn("highest-severity", mirror)
            self.assertIn("two rerender cap", mirror)
            self.assertIn("TIER3_WISH", mirror)

        for rel in (
            ".claude/agents/qc-judge.md",
            ".codex/agents/qc-judge.toml",
        ):
            mirror = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("qc/qc_report.json", mirror)
            self.assertIn("does not trust/consume render history or PRE-QC verdict commentary", mirror)
            self.assertIn("R0-R5", mirror)
            self.assertIn("fixed remedy taxonomy", mirror)
            self.assertIn("malformed report = HOLD", mirror)

    def test_qc_contract_uses_exact_inputs_normalized_schema_and_no_legacy_verdicts(self):
        source = json.loads((ROOT / "agents" / "source" / "agents.json").read_text(encoding="utf-8"))
        by_name = {agent["name"]: agent for agent in source["agents"]}

        canonical_render = "\n".join(by_name["render-inspector"]["instructions"])
        canonical_qc = "\n".join(by_name["qc-judge"]["instructions"])
        claude_render = (ROOT / ".claude" / "agents" / "render-inspector.md").read_text(encoding="utf-8")
        codex_render = (ROOT / ".codex" / "agents" / "render-inspector.toml").read_text(encoding="utf-8")
        claude_qc = (ROOT / ".claude" / "agents" / "qc-judge.md").read_text(encoding="utf-8")
        codex_qc = (ROOT / ".codex" / "agents" / "qc-judge.toml").read_text(encoding="utf-8")
        pipeline = (ROOT / "knowledge" / "RENDER_PIPELINE_v1.md").read_text(encoding="utf-8")

        exact_inputs = (
            "Input surface exactly five sources only: final images; raw sources; approved pack; "
            "resolved intent/qc_focus; canonical qc_rubric."
        )
        qc_schema = (
            "qc-judge top-level verdict only PASS|HOLD|NOT_POSTABLE; "
            "selected_remedy only HOLD|RENDER|FRONT_SWAP|TYPESET|PASS|BACKLOG|NOT_POSTABLE."
        )
        render_schema = (
            "PRE-QC readiness status only READY_FOR_QC|HOLD; "
            "selected_remedy only HOLD|RENDER|FRONT_SWAP|TYPESET|PASS|BACKLOG|NOT_POSTABLE."
        )
        excluded_inputs = (
            "Explicitly no render history, PRE-QC verdict/commentary, or paraphrased context."
        )

        for text in (canonical_qc, claude_qc, codex_qc):
            self.assertIn(exact_inputs, text)
            self.assertIn(excluded_inputs, text)
            self.assertIn(qc_schema, text)
            self.assertIn("malformed machine report -> HOLD", text)

        for text in (canonical_render, claude_render, codex_render):
            self.assertIn(render_schema, text)
            self.assertIn("malformed machine report -> HOLD", text)

        legacy_strings = (
            "RE-GENERATE",
            "FALLBACK",
            "PASS-thô",
            "FRONT-SWAP",
            "RE-RENDER",
            "PASS /",
        )
        for text in (canonical_render, canonical_qc, claude_render, codex_render, claude_qc, codex_qc):
            for legacy in legacy_strings:
                self.assertNotIn(legacy, text)

        for legacy in legacy_strings:
            self.assertNotIn(legacy, pipeline)

    def test_render_pipeline_documents_intent_aware_qc_latency_contract(self):
        pipeline = (ROOT / "knowledge" / "RENDER_PIPELINE_v1.md").read_text(encoding="utf-8")

        for phrase in (
            "python tools/preqc_sheet.py {id}",
            "machine prechecks before rerender",
            "shadow learning async",
            "one QC per stage",
            "bounded action",
            "qc/qc_report.json",
            "python tools/render_farm.py --listing-dir listings/{id} --blocks '02,03' --force",
        ):
            self.assertIn(phrase, pipeline)

    def test_operator_docs_name_policy_and_qc_contracts(self):
        pipeline = (ROOT / "knowledge" / "RENDER_PIPELINE_v1.md").read_text(encoding="utf-8")

        self.assertIn("knowledge\\visual_harness\\policy.json", pipeline)
        self.assertIn("tools\\qc_harness.py", pipeline)
        self.assertIn("run_report.json", pipeline)

    def test_operator_docs_lock_exact_harness_commands_and_gates(self):
        docs = "\n".join(
            [
                (ROOT / "CLAUDE.md").read_text(encoding="utf-8"),
                (ROOT / "AGENTS.md").read_text(encoding="utf-8"),
                (ROOT / "knowledge" / "RENDER_PIPELINE_v1.md").read_text(encoding="utf-8"),
                (ROOT / "RENDER_PIPELINE_TECH_REVIEW.md").read_text(encoding="utf-8"),
            ]
        )
        required = (
            "python tools\\visual_harness.py validate --root knowledge\\visual_harness",
            "python tools\\visual_harness.py intake --root knowledge\\visual_harness --record '{...}' --image-root <PATH>",
            "python tools\\visual_harness.py observe --root knowledge\\visual_harness --record '{...}'",
            "python tools\\visual_harness.py promote --root knowledge\\visual_harness --rule-id <RULE_ID> --state ACTIVE --approve-active",
            "python tools\\resolve_art_direction.py --pack listings\\{id}\\pack\\pack_render.json --out listings\\{id}\\pack\\pack_render_art.json",
            "python tools\\pack_lint.py --pack listings\\{id}\\pack\\pack_render_art.json --src listings\\{id}\\raw",
            "python tools\\render_farm.py --listing-dir listings\\{id} --dry-run",
            "python tools\\render_farm.py --listing-dir listings\\{id} --timeout-sec 1200",
            "python tools\\upscale_final.py {id}",
            "python tools\\preqc_sheet.py {id}",
            "python tools\\qc_harness.py validate --rubric knowledge\\visual_harness\\qc_rubric.json",
            "python tools\\qc_harness.py route --rubric knowledge\\visual_harness\\qc_rubric.json --findings '{...}' --attempts '{...}' --out listings\\{id}\\qc\\qc_report.json",
            "policy states OBSERVED|CANDIDATE|SHADOW|ACTIVE|QUARANTINED",
            "ACTIVE requires --approve-active and human approval",
            "render true requires exact human phrase",
            "human posts Shopee only after qc-judge PASS",
            "classification no crop/warp",
            "K=1 live pilot gate",
            "run_report.json",
        )

        for phrase in required:
            self.assertIn(phrase, docs)

    def test_agent_source_and_mirrors_lock_operator_commands(self):
        source = json.loads((ROOT / "agents" / "source" / "agents.json").read_text(encoding="utf-8"))
        canonical = "\n".join(
            line
            for agent in source["agents"]
            for line in (
                agent.get("instructions", [])
                if isinstance(agent.get("instructions", []), list)
                else [agent.get("instructions", "")]
            )
        )

        for rel in (
            ".claude/agents/visual-curator.md",
            ".codex/agents/visual-curator.toml",
            ".claude/agents/render-inspector.md",
            ".codex/agents/render-inspector.toml",
            ".claude/agents/qc-judge.md",
            ".codex/agents/qc-judge.toml",
        ):
            mirror = (ROOT / rel).read_text(encoding="utf-8")
            for phrase in (
                "python tools\\visual_harness.py validate --root knowledge\\visual_harness",
                "python tools\\visual_harness.py intake --root knowledge\\visual_harness --record '{...}' --image-root <PATH>",
                "python tools\\visual_harness.py promote --root knowledge\\visual_harness --rule-id <RULE_ID> --state ACTIVE --approve-active",
                "python tools\\qc_harness.py route --rubric knowledge\\visual_harness\\qc_rubric.json --findings '{...}' --attempts '{...}' --out listings\\{id}\\qc\\qc_report.json",
            ):
                self.assertIn(phrase, canonical)
                self.assertIn(phrase, mirror)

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
