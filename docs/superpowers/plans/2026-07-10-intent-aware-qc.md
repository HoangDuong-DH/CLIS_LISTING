# Intent-Aware QC And Remediation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add ordered machine-readable QC and one-action remediation without delaying postable listings or replacing independent visual judgment.

**Architecture:** `tools/qc_harness.py` validates a canonical rubric, orders findings, selects exactly one remedy, and enforces attempt caps. PRE-QC remains a visual side-by-side artifact but gains deterministic completeness/provenance output; `qc-judge` emits the final machine report and concise human verdict.

**Tech Stack:** Python 3 stdlib, Pillow already used by PRE-QC/export, JSON, `unittest`, canonical agent sync.

## Global Constraints

- QC order is `R0_READY`, `R1_TRUTH`, `R2_TEXT_IDENTITY`, `R3_INTENT`, `R4_AESTHETIC`, `R5_SET_EXPORT`.
- A later aesthetic result cannot override truth, compliance, source, or text failure.
- Remedy IDs are limited to `HOLD`, `RENDER`, `FRONT_SWAP`, `TYPESET`, `PASS`, `BACKLOG`, `NOT_POSTABLE`.
- One report selects exactly one active remedy and one root lever.
- Each block receives at most two targeted rerenders.
- `TIER3_WISH` becomes non-blocking `BACKLOG`.
- PRE-QC PNG sheets remain available and missing inputs become hard errors rather than silent skips.
- QC never invents claims, documents, prices, bundles, or marketing intent.

---

### Task 1: Canonical Rubric And Deterministic Router

**Files:**
- Create: `knowledge/visual_harness/qc_rubric.json`
- Create: `tools/qc_harness.py`
- Create: `tests/test_qc_harness.py`

**Interfaces:**
- Produces: `validate_rubric(rubric: dict) -> list[str]`
- Produces: `validate_findings(findings: object) -> list[str]`
- Produces: `route_findings(findings: list[dict], rubric: dict, attempts: dict | None = None) -> dict`
- Produces: `write_report(path: Path, report: dict) -> None`

- [ ] **Step 1: Write failing validation and ordering tests**

```python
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
    self.assertTrue(any("duplicate" in e for e in self.mod.validate_rubric(rubric)))

def test_malformed_findings_fail_closed_and_report_is_atomic(self):
    report = self.mod.route_findings([{"block_id": "02"}], self.rubric)
    self.assertEqual("HOLD", report["selected_remedy"]["remedy_id"])
    self.mod.write_report(self.report_path, report)
    self.assertEqual(report, json.loads(self.report_path.read_text(encoding="utf-8")))
```

- [ ] **Step 2: Run RED**

Run: `python -m unittest tests.test_qc_harness -v`

Expected: FAIL because `tools/qc_harness.py` does not exist.

- [ ] **Step 3: Implement schema and deterministic order**

```python
STAGE_ORDER = {
    "R0_READY": 0, "R1_TRUTH": 1, "R2_TEXT_IDENTITY": 2,
    "R3_INTENT": 3, "R4_AESTHETIC": 4, "R5_SET_EXPORT": 5,
}
SEVERITY_ORDER = {"BLOCKER": 0, "MAJOR": 1, "MINOR": 2, "WISH": 3}
ALLOWED_REMEDIES = {"HOLD", "RENDER", "FRONT_SWAP", "TYPESET", "PASS", "BACKLOG", "NOT_POSTABLE"}

def route_findings(findings, rubric, attempts=None):
    attempts = attempts or {}
    definitions = {item["reason_code"]: item for item in rubric["reason_codes"]}
    expanded = []
    for finding in findings:
        definition = definitions[finding["reason_code"]]
        expanded.append({**definition, **finding})
    expanded.sort(key=lambda item: (
        STAGE_ORDER[item["stage"]], SEVERITY_ORDER[item["severity"]],
        str(item.get("block_id", "")), item["reason_code"],
    ))
    selected = expanded[0] if expanded else None
    return build_report(expanded, selected, attempts)

def write_report(path, report):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temp, path)
```

The canonical rubric must define stable reason codes for contract/readiness, truth/compliance, source fidelity, text/identity, intent, human realism, composition, style, export, and `TIER3_WISH`.

- [ ] **Step 4: Run GREEN**

Run: `python -m unittest tests.test_qc_harness -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add tools/qc_harness.py tests/test_qc_harness.py knowledge/visual_harness/qc_rubric.json
git commit -m "feat: add deterministic intent-aware qc router"
```

### Task 2: Bounded Remedy Selection

**Files:**
- Modify: `tools/qc_harness.py`
- Modify: `tests/test_qc_harness.py`

**Interfaces:**
- Extends: `route_findings(..., attempts)` with caps and route availability.

- [ ] **Step 1: Write failing cap, fallback, and malformed-report tests**

```python
def test_style_rerender_cap_becomes_not_postable(self):
    findings = [{"reason_code": "R4.AESTHETIC.STYLE", "block_id": "02", "root_lever": "lighting"}]
    report = self.mod.route_findings(findings, self.rubric, attempts={"02": 2})
    self.assertEqual("NOT_POSTABLE", report["selected_remedy"]["remedy_id"])

def test_tier3_wish_does_not_block(self):
    findings = [{"reason_code": "R4.AESTHETIC.TIER3_WISH", "block_id": "02", "root_lever": "polish"}]
    report = self.mod.route_findings(findings, self.rubric)
    self.assertEqual("BACKLOG", report["selected_remedy"]["remedy_id"])
    self.assertEqual("PASS", report["verdict"])
```

- [ ] **Step 2: Run RED**

Run: `python -m unittest tests.test_qc_harness -v`

Expected: FAIL because caps are not implemented.

- [ ] **Step 3: Implement one-lever cap handling**

The selected remedy contains only:

```python
{
    "remedy_id": remedy_id,
    "scope": selected.get("scope", "block"),
    "block_id": selected.get("block_id"),
    "root_lever": selected["root_lever"],
    "max_attempts": 2,
    "requires_human_gate": remedy_id in {"HOLD", "FRONT_SWAP", "TYPESET", "NOT_POSTABLE"},
}
```

No custom remedy string may be accepted from a finding.

- [ ] **Step 4: Run GREEN**

Run: `python -m unittest tests.test_qc_harness -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add tools/qc_harness.py tests/test_qc_harness.py
git commit -m "feat: bound qc remediation attempts"
```

### Task 3: PRE-QC Completeness And Manifest Binding

**Files:**
- Modify: `tools/preqc_sheet.py`
- Create: `tests/test_preqc_sheet.py`

**Interfaces:**
- Produces: `resolve_preqc_inputs(listing_dir: Path, manifest_path: Path | None = None) -> tuple[dict, Path, dict]`
- Produces: `build_sheets(listing_dir: Path, pack: dict, tasks: dict) -> dict`
- CLI remains compatible with listing ID and adds `--listing-dir`, `--manifest`, `--report`.

- [ ] **Step 1: Write failing completeness and pack-binding tests**

```python
def test_missing_render_is_hard_error(self):
    with self.assertRaisesRegex(RuntimeError, "missing render"):
        self.mod.build_sheets(self.listing_dir, self.pack, self.tasks)

def test_manifest_pack_path_wins_over_guessed_pack(self):
    pack, pack_path, manifest = self.mod.resolve_preqc_inputs(self.listing_dir, self.manifest_path)
    self.assertEqual(self.art_pack.resolve(), pack_path.resolve())
```

- [ ] **Step 2: Run RED**

Run: `python -m unittest tests.test_preqc_sheet -v`

Expected: FAIL because APIs are missing and current code silently skips missing renders.

- [ ] **Step 3: Extract functions and write additive JSON readiness report**

The report shape is:

```python
{
    "schema_version": "1.0.0",
    "listing_id": listing_id,
    "pack_path": str(pack_path),
    "manifest_path": str(manifest_path),
    "expected_blocks": expected_ids,
    "sheet_paths": sheet_paths,
    "missing_renders": [],
    "missing_sources": [],
    "status": "READY",
}
```

Keep existing PNG sheet naming and `final/` before `out/` lookup. Fail before partial success when expected render/source files are missing.

- [ ] **Step 4: Run GREEN and current listing PRE-QC**

Run: `python -m unittest tests.test_preqc_sheet -v`

Expected: PASS.

Run: `python tools/preqc_sheet.py --listing-dir listings/42762687273 --manifest listings/42762687273/render_manifest.json --report listings/42762687273/preqc/preqc_report.json`

Expected: exit 0 only when all expected artifacts exist.

- [ ] **Step 5: Commit**

```powershell
git add tools/preqc_sheet.py tests/test_preqc_sheet.py
git commit -m "feat: make preqc complete and manifest-bound"
```

### Task 4: QC Agent Contract And Machine Report

**Files:**
- Modify: `agents/source/agents.json`
- Modify: `knowledge/RENDER_PIPELINE_v1.md`
- Modify: `tests/test_sync_agent_configs.py`
- Generated: `.claude/agents/render-inspector.md`
- Generated: `.claude/agents/qc-judge.md`
- Generated: `.codex/agents/render-inspector.toml`
- Generated: `.codex/agents/qc-judge.toml`

**Interfaces:**
- `render-inspector` produces PRE-QC readiness and draft finding JSON.
- `qc-judge` produces `qc/qc_report.json` using canonical rubric and independently verifies final/raw/pack.

- [ ] **Step 1: Write failing generated-contract test**

```python
def test_qc_agents_require_machine_report_and_bounded_action(self):
    source = json.loads((self.root / "agents/source/agents.json").read_text(encoding="utf-8"))
    by_name = {agent["name"]: agent for agent in source["agents"]}
    self.assertIn("qc/qc_report.json", "\n".join(by_name["qc-judge"]["instructions"]))
    self.assertIn("highest-severity", "\n".join(by_name["render-inspector"]["instructions"]))
```

- [ ] **Step 2: Run RED**

Run: `python -m unittest tests.test_sync_agent_configs -v`

Expected: FAIL because machine report contract is absent.

- [ ] **Step 3: Update canonical instructions and pipeline doc**

Instructions must preserve independent final QC, ordered R0-R5 checks, one selected remedy, two-render cap, non-blocking wish behavior, and human posting gate.

- [ ] **Step 4: Generate and verify mirrors**

Run: `python tools/sync_agent_configs.py`

Run: `python tools/sync_agent_configs.py --check`

Expected: exit 0.

- [ ] **Step 5: Commit**

```powershell
git add agents/source/agents.json knowledge/RENDER_PIPELINE_v1.md tests/test_sync_agent_configs.py .claude/agents .codex/agents
git commit -m "feat: align agents with intent-aware qc"
```
