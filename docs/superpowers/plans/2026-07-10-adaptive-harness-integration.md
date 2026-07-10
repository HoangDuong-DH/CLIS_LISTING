# Adaptive Harness Integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Integrate visual policy, QC, and render provenance into one shared Claude/Codex operating contract and verify a real listing through dry-run without bypassing the human render gate.

**Architecture:** Canonical agents and pipeline docs call the same policy/resolver/QC/render tools. Integration tests validate the complete no-render contract; a listing dry-run snapshots policy and task identity, then execution stops until the user separately types `chạy thật`.

**Tech Stack:** Python 3 stdlib, existing unittest suite, canonical agent generator, real listing fixtures.

## Global Constraints

- Claude Code remains operator and compliance gate.
- Codex remains technical executor and render-engine maintainer.
- `tools/` is the shared contract; manifest/run report are shared facts.
- Human approval remains mandatory for policy activation, true render, and Shopee posting.
- No live image render occurs under this plan without the exact human phrase `chạy thật` after dry-run review.
- Locked pack marketing and source fields remain immutable.

---

### Task 1: Full Pipeline Contract Integration Test

**Files:**
- Create: `tests/test_adaptive_harness_integration.py`
- Modify: `tools/pack_lint.py`

**Interfaces:**
- Consumes all prior-plan public interfaces.

- [ ] **Step 1: Write failing end-to-end no-render test**

```python
def test_policy_resolve_lint_qc_identity_pipeline(self):
    resolved = self.resolver.resolve_pack(self.pack, self.policy)
    self.assertEqual(self.pack["blocks"][0]["negative"], resolved["blocks"][0]["negative"])
    self.assertEqual(["rule-1"], resolved["art_direction_meta"]["rule_ids"])
    errors, warnings, count = self.linter.lint_pack(self.write_pack(resolved), self.raw)
    self.assertEqual([], errors)
    tasks = self.farm.tasks_from_pack(self.pack_path, str(self.raw), str(self.out))
    self.assertEqual(1, len(tasks))
```

- [ ] **Step 2: Run RED**

Run: `python -m unittest tests.test_adaptive_harness_integration -v`

Expected: FAIL until all prior interfaces are integrated.

- [ ] **Step 3: Add only required lint support**

Teach lint to validate `art_direction_meta`, resolver-owned execution fields, and policy conflict diagnostics without treating QC-only metadata as render identity. Keep existing source/path/aspect rules.

- [ ] **Step 4: Run GREEN**

Run: `python -m unittest tests.test_adaptive_harness_integration -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add tests/test_adaptive_harness_integration.py tools/pack_lint.py
git commit -m "test: integrate adaptive visual harness contract"
```

### Task 2: Canonical Docs And Operator Commands

**Files:**
- Modify: `CLAUDE.md`
- Modify: `AGENTS.md`
- Modify: `knowledge/RENDER_PIPELINE_v1.md`
- Modify: `RENDER_PIPELINE_TECH_REVIEW.md`
- Modify: `ledger/LESSON_LEDGER_IMG.md`
- Test: `tests/test_sync_agent_configs.py`

**Interfaces:**
- Documents exact intake, validate, resolve, lint, dry-run, QC, and activation commands.

- [ ] **Step 1: Write failing documentation-contract assertions**

```python
def test_operator_docs_name_policy_and_qc_contracts(self):
    pipeline = (self.root / "knowledge/RENDER_PIPELINE_v1.md").read_text(encoding="utf-8")
    self.assertIn("knowledge\\visual_harness\\policy.json", pipeline)
    self.assertIn("tools\\qc_harness.py", pipeline)
    self.assertIn("run_report.json", pipeline)
```

- [ ] **Step 2: Run RED**

Run: `python -m unittest tests.test_sync_agent_configs -v`

Expected: FAIL because docs lack new contracts.

- [ ] **Step 3: Update docs and append traced lesson**

Document precedence, policy states, one-action QC, two-render cap, classification no-crop/no-warp, run-report provenance, parallel activation gate, and exact human gates. Append one dated ledger entry naming this implementation and observed contract mismatch; do not rewrite existing ledger history.

- [ ] **Step 4: Regenerate and verify agents**

Run: `python tools/sync_agent_configs.py`

Run: `python tools/sync_agent_configs.py --check`

Expected: exit 0.

- [ ] **Step 5: Commit**

```powershell
git add CLAUDE.md AGENTS.md knowledge/RENDER_PIPELINE_v1.md RENDER_PIPELINE_TECH_REVIEW.md ledger/LESSON_LEDGER_IMG.md tests/test_sync_agent_configs.py agents/source/agents.json .claude/agents .codex/agents
git commit -m "docs: integrate adaptive render harness operations"
```

### Task 3: Full Verification And Real Listing Dry-Run

**Files:**
- No production file changes unless verification exposes a regression; any fix requires a failing test first.
- Generated dry-run artifacts remain listing-local and follow existing ignore rules.

**Interfaces:**
- Verifies listing `42762687273` through contract, resolver, dry-run, export/pre-QC readiness where artifacts already exist.

- [ ] **Step 1: Run full unit/integration suite**

Run: `python -m unittest discover -s tests -v`

Expected: all tests PASS, zero failures/errors.

- [ ] **Step 2: Verify canonical agent drift**

Run: `python tools/sync_agent_configs.py --check`

Expected: exit 0.

- [ ] **Step 3: Validate and resolve the real pack**

Run: `python tools/visual_harness.py validate --root knowledge/visual_harness`

Run: `python tools/pack_lint.py --pack listings/42762687273/pack/pack_render.json --src listings/42762687273/raw`

Run: `python tools/resolve_art_direction.py --pack listings/42762687273/pack/pack_render.json --out listings/42762687273/pack/pack_render_art.json --policy knowledge/visual_harness/policy.json`

Run: `python tools/pack_lint.py --pack listings/42762687273/pack/pack_render_art.json --src listings/42762687273/raw`

Expected: visual harness valid; both lints report zero errors.

- [ ] **Step 4: Generate real listing dry-run only**

Run: `python tools/render_farm.py --listing-dir listings/42762687273 --dry-run --manifest listings/42762687273/render_manifest_preflight.json`

Expected: task list includes content identity and policy provenance, with no Codex/image generation process started.

- [ ] **Step 5: Inspect existing artifact readiness without rerendering**

Run: `python tools/preqc_sheet.py --listing-dir listings/42762687273 --manifest listings/42762687273/render_manifest.json --report listings/42762687273/preqc/preqc_report.json`

Expected: either READY with exact counts or an explicit HOLD listing missing paths; no silent skip.

- [ ] **Step 6: Stop at human render gate**

Report dry-run manifest, policy/version/hash, unresolved HOLD reasons, and the exact command that would run after the user types `chạy thật`. Do not run it under this plan.

