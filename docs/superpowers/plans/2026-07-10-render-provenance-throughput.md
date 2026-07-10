# Render Provenance And Throughput Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make resume identity and output provenance trustworthy, produce immutable attempt telemetry, and prepare safe parallel rendering without reducing image quality.

**Architecture:** The farm hashes raw bytes and complete execution identity, validates outputs before skip, and writes both rolling manifest state and an immutable per-run report. The backend extracts the exact generated artifact path from its own Codex session output and rejects ambiguous/global-latest handoff; parallel remains opt-in until a real collision pilot passes.

**Tech Stack:** Python 3 stdlib, Pillow PNG validation, Codex CLI, `unittest`, fake subprocess fixtures.

## Global Constraints

- Native edit remains the image engine; no lower-quality routing.
- Final-image caching across insights is prohibited.
- Classification images are dedicated native square renders, never gallery crops or aspect warps.
- Default native Codex concurrency remains `K=1` until provenance tests and a gated real pilot pass.
- Farm owns retry state; backend retries default to one.
- Task identity includes ordered raw content, requested size, pack/policy/backend/model/template identity.
- Rolling manifest remains resume truth; immutable run report stores every attempt.

---

### Task 1: Content-Based Task Identity And Resume Validation

**Files:**
- Modify: `tools/render_farm.py`
- Modify: `tests/test_render_farm.py`

**Interfaces:**
- Produces: `ordered_source_hash(paths: list[str]) -> str`
- Produces: `build_task_identity(task: dict, pack_hash: str, backend_hash: str, template_hash: str, model_id: str) -> dict`
- Extends: `is_done(task, man, force=False) -> bool` to revalidate output/hash/dimensions.

- [ ] **Step 1: Write failing same-size/same-mtime content test**

```python
def test_source_content_change_invalidates_resume_even_when_size_and_mtime_match(self):
    first = self.raw / "a.png"
    first.write_bytes(b"aaaa")
    old_mtime = first.stat().st_mtime
    hash_a = self.mod.ordered_source_hash([str(first)])
    first.write_bytes(b"bbbb")
    os.utime(first, (old_mtime, old_mtime))
    self.assertNotEqual(hash_a, self.mod.ordered_source_hash([str(first)]))

def test_task_identity_includes_execution_contract(self):
    identity = self.mod.build_task_identity(
        {"prompt_hash": "p", "source_hash": "s", "source_order": ["a.png"],
         "size": "1024x1024", "policy_hash": "policy"},
        pack_hash="pack", backend_hash="backend", template_hash="template", model_id="gpt-image-2",
    )
    self.assertEqual("1024x1024", identity["requested_size"])
    self.assertEqual("policy", identity["policy_hash"])
    self.assertIn("task_identity_hash", identity)
```

- [ ] **Step 2: Run RED**

Run: `python -m unittest tests.test_render_farm -v`

Expected: FAIL because ordered byte hashing is missing.

- [ ] **Step 3: Implement ordered byte identity**

```python
def ordered_source_hash(paths):
    digest = hashlib.sha256()
    for index, path in enumerate(paths):
        raw = Path(path).read_bytes()
        digest.update(str(index).encode("ascii"))
        digest.update(b"\0")
        digest.update(Path(path).name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(hashlib.sha256(raw).digest())
    return digest.hexdigest()[:12]
```

Store a canonical `task_identity_hash`; `is_done` must validate PNG, requested aspect/size contract, recorded `output_hash`, and identity before returning true.

- [ ] **Step 4: Run GREEN**

Run: `python -m unittest tests.test_render_farm -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add tools/render_farm.py tests/test_render_farm.py
git commit -m "fix: bind render resume to content identity"
```

### Task 2: Immutable Per-Run Attempt Report

**Files:**
- Modify: `tools/render_farm.py`
- Modify: `tests/test_render_farm.py`

**Interfaces:**
- Produces class: `RunReport(path: Path, run_meta: dict)`
- Produces methods: `start_attempt(task: dict, attempt: int, worker_id: str) -> str`, `finish_attempt(attempt_id: str, result: dict) -> None`, `finalize(status: str) -> None`.
- Extends `run_one(..., run_report: RunReport | None = None)`.

- [ ] **Step 1: Write failing attempt-history test**

```python
def test_run_report_preserves_all_attempts(self):
    report = self.mod.RunReport(self.path, {"run_id": "r1"})
    a1 = report.start_attempt(self.task, 1, "worker-1")
    report.finish_attempt(a1, {"status": "failed", "error": "timeout"})
    a2 = report.start_attempt(self.task, 2, "worker-1")
    report.finish_attempt(a2, {"status": "done", "output_hash": "abc"})
    data = json.loads(self.path.read_text(encoding="utf-8"))
    self.assertEqual(["failed", "done"], [a["status"] for a in data["attempts"]])
```

- [ ] **Step 2: Run RED**

Run: `python -m unittest tests.test_render_farm -v`

Expected: FAIL because `RunReport` is missing.

- [ ] **Step 3: Implement atomic append-by-rewrite report**

Each attempt records `attempt_id`, `task_id`, `attempt`, `worker_id`, queue/start/end timestamps, duration, requested size, prompt/source/task identity hashes, backend/policy/farm hashes, exact artifact path/hash, status, and bounded error. Writes use a temp file plus `os.replace` under a lock.

- [ ] **Step 4: Run GREEN**

Run: `python -m unittest tests.test_render_farm -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add tools/render_farm.py tests/test_render_farm.py
git commit -m "feat: record immutable render attempt telemetry"
```

### Task 3: Exact Codex Session Artifact Provenance

**Files:**
- Modify: `tools/gpt_image_2_composite.py`
- Modify: `tests/test_gpt_image_2_composite.py`

**Interfaces:**
- Produces: `extract_generated_artifacts(output: str) -> list[Path]`
- Produces: `select_session_artifact(output: str, run_started_ns: int) -> Path`
- Extends: `run_codex(...)` to copy only the exact single artifact named by that Codex execution and write provenance sidecar `<out>.provenance.json`.

- [ ] **Step 1: Write failing exact-path and ambiguity tests**

```python
def test_extracts_exact_generated_image_path(self):
    output = 'generated image: C:\\tmp\\generated_images\\ig_123.png\n'
    self.assertEqual([Path(r"C:\tmp\generated_images\ig_123.png")], self.mod.extract_generated_artifacts(output))

def test_ambiguous_session_artifacts_fail_closed(self):
    output = "generated image: C:\\x\\ig_1.png\ngenerated image: C:\\x\\ig_2.png\n"
    with self.assertRaisesRegex(RuntimeError, "exactly one"):
        self.mod.select_session_artifact(output, 0)
```

- [ ] **Step 2: Run RED**

Run: `python -m unittest tests.test_gpt_image_2_composite -v`

Expected: FAIL because parser/provenance APIs are missing.

- [ ] **Step 3: Implement session-bound extraction**

Update the full prompt to prohibit scanning or copying the global latest image and to perform exactly one image generation. Backend parsing, not model narration, chooses the exact generated path from this process output. It validates existence, PNG format, and modification time not older than `run_started_ns`; ambiguity is failure.

Sidecar shape:

```python
{
    "schema_version": "1.0.0",
    "session_id": session_id,
    "workdir": str(work),
    "generated_artifact": str(source),
    "generated_hash": file_sha256(source),
    "output_path": str(out),
    "output_hash": file_sha256(out),
}
```

- [ ] **Step 4: Run GREEN**

Run: `python -m unittest tests.test_gpt_image_2_composite -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add tools/gpt_image_2_composite.py tests/test_gpt_image_2_composite.py
git commit -m "fix: bind image output to codex session artifact"
```

### Task 4: Safe Priority Scheduling And Classification Guard

**Files:**
- Modify: `tools/render_farm.py`
- Modify: `tools/upscale_final.py`
- Modify: `tests/test_render_farm.py`
- Modify: `tests/test_portable_tools.py`

**Interfaces:**
- Produces: `task_priority(task: dict) -> tuple[int, str]`
- Produces: `classification_target(block: dict, actual_size: tuple[int, int]) -> tuple[int, int]`
- Produces: `resolve_export_pack(listing_dir: Path, manifest_path: Path | None = None) -> tuple[dict, Path]`

- [ ] **Step 1: Write failing priority and no-warp tests**

```python
def test_high_risk_blocks_schedule_before_simple_product_only(self):
    tasks = [self.simple_task, self.people_task, self.combo_task]
    ordered = sorted(tasks, key=self.mod.task_priority)
    self.assertEqual([self.people_task["task_id"], self.combo_task["task_id"]], [t["task_id"] for t in ordered[:2]])

def test_non_square_classification_is_hold_not_resize(self):
    with self.assertRaisesRegex(ValueError, "classification render must be square"):
        self.mod.classification_target({"section": "phanloai"}, (1024, 1536))

def test_export_uses_manifest_pack_snapshot(self):
    pack, path = self.mod.resolve_export_pack(self.listing_dir, self.manifest_path)
    self.assertEqual(self.run_pack.resolve(), path.resolve())
```

- [ ] **Step 2: Run RED**

Run: `python -m unittest tests.test_render_farm tests.test_portable_tools -v`

Expected: FAIL because priority and aspect guard are missing.

- [ ] **Step 3: Implement deterministic structural priority and square guard**

Priority may use only structured risk, people presence, topology, text mode, and block ID. It may not change model, size, quality, or prompt content. `upscale_final` must resolve the exact pack snapshot from `render_manifest.json` (or explicit `--manifest`) and may downscale a valid square native render to `800x800`; it must not warp a non-square render.

- [ ] **Step 4: Run GREEN**

Run: `python -m unittest tests.test_render_farm tests.test_portable_tools -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add tools/render_farm.py tools/upscale_final.py tests/test_render_farm.py tests/test_portable_tools.py
git commit -m "feat: prioritize risky renders and block classification warp"
```

### Task 5: Parallel Provenance Simulation Without Enabling Parallel By Default

**Files:**
- Modify: `tests/test_render_farm.py`
- Modify: `tests/test_gpt_image_2_composite.py`
- Modify: `knowledge/RENDER_PIPELINE_v1.md`

**Interfaces:**
- Verifies existing `--allow-parallel-codex` remains explicit opt-in.

- [ ] **Step 1: Write two-worker collision simulation**

```python
def test_two_sessions_cannot_claim_each_others_artifact(self):
    a = self.make_session("a", b"image-a")
    b = self.make_session("b", b"image-b")
    self.assertNotEqual(a["generated_hash"], b["generated_hash"])
    self.assertEqual(a["generated_hash"], a["output_hash"])
    self.assertEqual(b["generated_hash"], b["output_hash"])
```

- [ ] **Step 2: Run RED or verify the test catches deliberately crossed sidecars**

Run: `python -m unittest tests.test_gpt_image_2_composite -v`

Expected: the crossed-artifact fixture FAILS; restore correct fixture and continue.

- [ ] **Step 3: Document activation gate**

Document that simulation PASS does not authorize default `K>1`. A gated real pilot must render at least two simultaneous distinct prompts/sources and prove each output/sidecar hash belongs to its own task before changing the default.

- [ ] **Step 4: Run GREEN**

Run: `python -m unittest tests.test_render_farm tests.test_gpt_image_2_composite -v`

Expected: PASS with default effective K still `1`.

- [ ] **Step 5: Commit**

```powershell
git add tests/test_render_farm.py tests/test_gpt_image_2_composite.py knowledge/RENDER_PIPELINE_v1.md
git commit -m "test: prove render artifact ownership isolation"
```
