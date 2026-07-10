# Visual Policy And Resolver Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a versioned exemplar/observation/technique policy that deterministically enhances art direction without selecting by business identity or mutating approved pack fields.

**Architecture:** `tools/visual_harness.py` owns schema validation, canonical hashing, trace independence, selector matching, conflict detection, and policy state transitions. `tools/resolve_art_direction.py` consumes only `ACTIVE` rules, writes resolver-owned execution fields plus provenance, and keeps its existing CLI contract.

**Tech Stack:** Python 3 stdlib, JSON, `unittest`, existing pack schema and agent sync generator.

## Global Constraints

- The base image model is not retrained.
- Never select by brand, shop, SKU, listing ID, filename, claim text, price, or business value.
- Only `ACTIVE` rules affect production output.
- Human approval is mandatory for transition to `ACTIVE`.
- One rule writes exactly one typed effect.
- Approved `prompt`, `negative`, `source_images`, `variants`, aspect, output, and quoted overlay strings remain immutable.
- Missing/invalid configured policy fails closed; an explicitly omitted policy uses current generic defaults.
- `tools/resolve_art_direction.py --pack IN --out OUT` remains compatible.
- Canonical agent source remains `agents/source/agents.json`.

---

### Task 1: Canonical Visual Harness Data And Validation

**Files:**
- Create: `tools/visual_harness.py`
- Create: `knowledge/visual_harness/exemplars.json`
- Create: `knowledge/visual_harness/observations.json`
- Create: `knowledge/visual_harness/techniques.json`
- Create: `knowledge/visual_harness/policy.json`
- Test: `tests/test_visual_harness.py`

**Interfaces:**
- Produces: `canonical_hash(value: object) -> str`
- Produces: `load_json(path: Path) -> object`
- Produces: `validate_exemplars(data: object) -> list[str]`
- Produces: `validate_observations(data: object) -> list[str]`
- Produces: `validate_techniques(data: object) -> list[str]`
- Produces: `validate_policy(data: object) -> list[str]`

- [ ] **Step 1: Write failing schema and canonical-hash tests**

```python
def test_policy_rejects_forbidden_selector_and_multiple_effects(self):
    policy = {"version": "1.0.0", "rules": [{
        "rule_id": "r1", "state": "ACTIVE",
        "selector": {"brand": "x"},
        "effects": {"product_occupancy": "large", "prop_density": "low"},
        "evidence_ids": ["obs-1", "obs-2"], "human_approved": True,
    }]}
    errors = self.mod.validate_policy(policy)
    self.assertTrue(any("forbidden selector" in e for e in errors))
    self.assertTrue(any("exactly one effect" in e for e in errors))

def test_canonical_hash_is_key_order_independent(self):
    self.assertEqual(
        self.mod.canonical_hash({"b": 2, "a": 1}),
        self.mod.canonical_hash({"a": 1, "b": 2}),
    )
```

- [ ] **Step 2: Run RED**

Run: `python -m unittest tests.test_visual_harness -v`

Expected: FAIL because `tools/visual_harness.py` does not exist.

- [ ] **Step 3: Implement minimal validators and canonical hash**

```python
POLICY_STATES = {"OBSERVED", "CANDIDATE", "SHADOW", "ACTIVE", "QUARANTINED"}
FORBIDDEN_SELECTOR_KEYS = {
    "brand", "shop", "sku", "listing", "listing_id", "filename",
    "claim", "claim_text", "price", "business_value",
}

def canonical_hash(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True,
                     separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()

def validate_policy(data):
    errors = []
    if not isinstance(data, dict) or not isinstance(data.get("rules"), list):
        return ["policy.rules must be a list"]
    for index, rule in enumerate(data["rules"]):
        prefix = "rules[%d]" % index
        selector = rule.get("selector", {})
        forbidden = sorted(set(selector) & FORBIDDEN_SELECTOR_KEYS)
        if forbidden:
            errors.append("%s forbidden selector keys: %s" % (prefix, ", ".join(forbidden)))
        effects = rule.get("effects", {})
        if not isinstance(effects, dict) or len(effects) != 1:
            errors.append("%s must have exactly one effect" % prefix)
        if rule.get("state") not in POLICY_STATES:
            errors.append("%s invalid state" % prefix)
        if rule.get("state") == "ACTIVE" and rule.get("human_approved") is not True:
            errors.append("%s ACTIVE requires human_approved=true" % prefix)
    return errors
```

Create each canonical JSON file with an explicit schema version and empty list, for example:

```json
{"schema_version":"1.0.0","exemplars":[]}
```

- [ ] **Step 4: Run GREEN and regression suite**

Run: `python -m unittest tests.test_visual_harness -v`

Expected: PASS.

Run: `python -m unittest discover -s tests -v`

Expected: existing tests remain PASS.

- [ ] **Step 5: Commit**

```powershell
git add tools/visual_harness.py tests/test_visual_harness.py knowledge/visual_harness
git commit -m "feat: add visual harness policy schemas"
```

### Task 2: Evidence Intake And Controlled Promotion

**Files:**
- Modify: `tools/visual_harness.py`
- Test: `tests/test_visual_harness.py`

**Interfaces:**
- Consumes: validators from Task 1.
- Produces: `independent_trace_key(observation: dict) -> str`
- Produces: `intake_exemplar(registry: dict, record: dict, root: Path) -> dict`
- Produces: `append_observation(store: dict, observation: dict) -> dict`
- Produces: `promote_rule(policy: dict, rule_id: str, observations: dict, target_state: str, human_approved: bool = False) -> dict`
- Produces CLI: `python tools/visual_harness.py validate --root knowledge/visual_harness`

- [ ] **Step 1: Write failing evidence and state-transition tests**

```python
def test_same_root_incident_counts_once(self):
    a = {"listing_id": "1", "block_id": "02", "source_hash": "s", "root_incident": "x"}
    b = dict(a, output_hash="different")
    self.assertEqual(self.mod.independent_trace_key(a), self.mod.independent_trace_key(b))

def test_intake_hashes_existing_image_and_rejects_duplicate_id(self):
    image = self.root / "good.png"
    image.write_bytes(b"png-fixture")
    registry = {"schema_version": "1.0.0", "exemplars": []}
    record = {
        "exemplar_id": "ex-1", "kind": "POSITIVE", "image_path": "good.png",
        "context": {"section": "gallery"}, "allowed_transfer": ["lighting"],
        "scrub_status": {"identity": "NON_TRANSFERABLE"},
    }
    updated = self.mod.intake_exemplar(registry, record, self.root)
    self.assertEqual(hashlib.sha256(b"png-fixture").hexdigest(), updated["exemplars"][0]["file_hash"])
    with self.assertRaisesRegex(ValueError, "duplicate exemplar_id"):
        self.mod.intake_exemplar(updated, record, self.root)

def test_active_requires_two_independent_traces_and_human_approval(self):
    policy = {"version": "1.0.0", "rules": [{
        "rule_id": "r1", "state": "CANDIDATE", "selector": {"section": "gallery"},
        "effects": {"prop_density": "low"}, "evidence_ids": ["o1", "o2"],
        "human_approved": False,
    }]}
    observations = {"observations": [
        {"observation_id": "o1", "listing_id": "1", "block_id": "02", "source_hash": "a", "root_incident": "props"},
        {"observation_id": "o2", "listing_id": "2", "block_id": "02", "source_hash": "b", "root_incident": "props"},
    ]}
    with self.assertRaisesRegex(ValueError, "human approval"):
        self.mod.promote_rule(policy, "r1", observations, "ACTIVE")
```

- [ ] **Step 2: Run RED**

Run: `python -m unittest tests.test_visual_harness -v`

Expected: FAIL because intake/promotion APIs are missing.

- [ ] **Step 3: Implement bounded transitions and atomic JSON writes**

```python
ALLOWED_TRANSITIONS = {
    "OBSERVED": {"CANDIDATE"},
    "CANDIDATE": {"SHADOW", "QUARANTINED"},
    "SHADOW": {"ACTIVE", "QUARANTINED"},
    "ACTIVE": {"QUARANTINED"},
    "QUARANTINED": set(),
}

def independent_trace_key(observation):
    fields = ("listing_id", "block_id", "source_hash", "root_incident")
    return canonical_hash({k: observation.get(k) for k in fields})

def intake_exemplar(registry, record, root):
    result = copy.deepcopy(registry)
    if any(item.get("exemplar_id") == record.get("exemplar_id") for item in result["exemplars"]):
        raise ValueError("duplicate exemplar_id: %s" % record.get("exemplar_id"))
    image = (Path(root) / record["image_path"]).resolve()
    if not image.is_file() or Path(root).resolve() not in image.parents:
        raise ValueError("exemplar image must exist under root")
    item = copy.deepcopy(record)
    item["file_hash"] = hashlib.sha256(image.read_bytes()).hexdigest()
    result["exemplars"].append(item)
    return result

def append_observation(store, observation):
    result = copy.deepcopy(store)
    if any(item.get("observation_id") == observation.get("observation_id")
           for item in result["observations"]):
        raise ValueError("duplicate observation_id: %s" % observation.get("observation_id"))
    result["observations"].append(copy.deepcopy(observation))
    return result

def promote_rule(policy, rule_id, observations, target_state, human_approved=False):
    result = copy.deepcopy(policy)
    rule = next((r for r in result["rules"] if r.get("rule_id") == rule_id), None)
    if rule is None:
        raise ValueError("unknown rule_id: %s" % rule_id)
    if target_state not in ALLOWED_TRANSITIONS.get(rule["state"], set()):
        raise ValueError("invalid transition: %s -> %s" % (rule["state"], target_state))
    found = [o for o in observations.get("observations", [])
             if o.get("observation_id") in rule.get("evidence_ids", [])]
    if len({independent_trace_key(o) for o in found}) < 2:
        raise ValueError("at least two independent traces required")
    if target_state == "ACTIVE" and not human_approved:
        raise ValueError("human approval required")
    rule["state"] = target_state
    rule["human_approved"] = bool(human_approved) if target_state == "ACTIVE" else False
    return result
```

- [ ] **Step 4: Run GREEN**

Run: `python -m unittest tests.test_visual_harness -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add tools/visual_harness.py tests/test_visual_harness.py
git commit -m "feat: add controlled visual policy promotion"
```

### Task 3: Deterministic Policy Selection And Conflict Detection

**Files:**
- Modify: `tools/visual_harness.py`
- Test: `tests/test_visual_harness.py`

**Interfaces:**
- Produces: `select_active_rules(policy: dict, context: dict) -> list[dict]`
- Produces: `compile_effects(rules: list[dict]) -> tuple[dict, list[dict]]`

- [ ] **Step 1: Write failing selection/conflict tests**

```python
def test_only_active_matching_rules_are_selected(self):
    policy = {"rules": [
        {"rule_id": "a", "state": "ACTIVE", "human_approved": True,
         "selector": {"section": "gallery"}, "effects": {"prop_density": "low"}},
        {"rule_id": "b", "state": "SHADOW", "human_approved": False,
         "selector": {"section": "gallery"}, "effects": {"camera": "frontal"}},
    ]}
    self.assertEqual(["a"], [r["rule_id"] for r in self.mod.select_active_rules(policy, {"section": "gallery"})])

def test_conflicting_effects_return_hold_diagnostic(self):
    effects, conflicts = self.mod.compile_effects([
        {"rule_id": "a", "effects": {"prop_density": "low"}},
        {"rule_id": "b", "effects": {"prop_density": "medium"}},
    ])
    self.assertEqual({}, effects)
    self.assertEqual(["a", "b"], conflicts[0]["rule_ids"])
```

- [ ] **Step 2: Run RED**

Run: `python -m unittest tests.test_visual_harness -v`

Expected: FAIL because selection APIs are missing.

- [ ] **Step 3: Implement deterministic generic matching**

```python
def select_active_rules(policy, context):
    selected = []
    for rule in policy.get("rules", []):
        if rule.get("state") != "ACTIVE" or rule.get("human_approved") is not True:
            continue
        selector = rule.get("selector", {})
        if all(context.get(key) == value for key, value in selector.items()):
            selected.append(rule)
    return sorted(selected, key=lambda r: r["rule_id"])
```

`compile_effects` must sort by `rule_id`, allow identical values, and emit a deterministic conflict object when different values target the same field.

- [ ] **Step 4: Run GREEN**

Run: `python -m unittest tests.test_visual_harness -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add tools/visual_harness.py tests/test_visual_harness.py
git commit -m "feat: compile active visual policy rules"
```

### Task 4: Resolver Integration And Negative Immutability

**Files:**
- Modify: `tools/resolve_art_direction.py`
- Modify: `tests/test_resolve_art_direction.py`

**Interfaces:**
- Consumes: `load_json`, `canonical_hash`, `select_active_rules`, `compile_effects`.
- Extends: `resolve_block(block: dict, policy: dict | None = None, policy_hash: str | None = None) -> dict`
- Extends: `resolve_pack(pack: dict, policy: dict | None = None) -> dict`
- Extends CLI with optional `--policy`; existing `--pack --out` remains valid.

- [ ] **Step 1: Replace the old negative-mutation expectation with failing immutability/provenance tests**

```python
def test_source_negative_is_immutable(self):
    block = self.sample_block()
    block["negative"] = "source locked negative"
    resolved = self.mod.resolve_block(block)
    self.assertEqual("source locked negative", resolved["negative"])
    self.assertIn("execution_negative", resolved["art_direction"])

def test_active_policy_adds_effect_and_provenance_only(self):
    block = self.sample_block()
    policy = {"version": "1.1.0", "rules": [{
        "rule_id": "r-props", "state": "ACTIVE", "human_approved": True,
        "selector": {"section": block["section"]},
        "effects": {"prop_density": "low"}, "evidence_ids": ["o1", "o2"],
    }]}
    resolved = self.mod.resolve_pack({"listing_id": "1", "blocks": [block]}, policy)
    meta = resolved["art_direction_meta"]
    self.assertEqual(["r-props"], meta["rule_ids"])
    self.assertEqual("1.1.0", meta["policy_version"])
```

- [ ] **Step 2: Run RED**

Run: `python -m unittest tests.test_resolve_art_direction -v`

Expected: FAIL because resolver mutates `negative` and does not accept policy.

- [ ] **Step 3: Implement resolver-owned execution fields**

Keep source `negative` untouched. Place existing execution negative text at `block["art_direction"]["execution_negative"]`; append it to the generated render prompt, not to the source field. Add policy effects at `art_direction.learned_effects` and pack-level metadata:

```python
result["art_direction_meta"] = {
    "mode": "append-only aesthetic execution",
    "policy_version": policy.get("version") if policy else None,
    "policy_hash": canonical_hash(policy) if policy else None,
    "rule_ids": sorted(applied_rule_ids),
    "technique_ids": sorted(applied_technique_ids),
}
```

If configured policy validation or conflict detection fails, raise `ValueError` before writing output. If `--policy` is omitted, preserve current generic behavior.

- [ ] **Step 4: Run GREEN and lint fixture pack**

Run: `python -m unittest tests.test_resolve_art_direction -v`

Expected: PASS.

Run: `python tools/resolve_art_direction.py --pack listings/42762687273/pack/pack_render.json --out listings/42762687273/pack/pack_render_art.json --policy knowledge/visual_harness/policy.json`

Expected: exits 0 and writes policy provenance without changing approved source fields.

- [ ] **Step 5: Commit**

```powershell
git add tools/resolve_art_direction.py tests/test_resolve_art_direction.py
git commit -m "feat: apply active visual policy in resolver"
```

### Task 5: Visual Curator Agent And Sync Contract

**Files:**
- Modify: `agents/source/agents.json`
- Modify: `AGENTS.md`
- Modify: `tests/test_sync_agent_configs.py`
- Generated: `.claude/agents/visual-curator.md`
- Generated: `.codex/agents/visual-curator.toml`

**Interfaces:**
- Adds canonical agent `visual-curator`.
- Adds routing for exemplar intake/distillation.

- [ ] **Step 1: Write failing sync/routing test**

```python
def test_visual_curator_is_generated_for_both_platforms(self):
    self.assertEqual(0, self.mod.generate(self.root, check=False))
    self.assertTrue((self.root / ".claude/agents/visual-curator.md").exists())
    self.assertTrue((self.root / ".codex/agents/visual-curator.toml").exists())
```

- [ ] **Step 2: Run RED**

Run: `python -m unittest tests.test_sync_agent_configs -v`

Expected: FAIL because the canonical agent is absent.

- [ ] **Step 3: Add the canonical agent**

The instructions must require typed records, identity scrubbing, two independent traces, no policy activation, no locked-knowledge edit, and no production render. Add AGENTS routing:

```text
- "exemplar / học ảnh mẫu / visual lesson / technique proposal" → agent `visual-curator`
```

- [ ] **Step 4: Generate and verify mirrors**

Run: `python tools/sync_agent_configs.py`

Run: `python tools/sync_agent_configs.py --check`

Expected: exit 0 with no drift.

- [ ] **Step 5: Commit**

```powershell
git add agents/source/agents.json AGENTS.md tests/test_sync_agent_configs.py .claude/agents .codex/agents
git commit -m "feat: add canonical visual curator agent"
```
