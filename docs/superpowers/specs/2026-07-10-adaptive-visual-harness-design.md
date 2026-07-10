# Adaptive Visual Harness Design

**Date:** 2026-07-10

**Status:** Proposed for human review

**Scope:** Exemplar learning, reusable visual techniques, resolver integration, intent-aware QC, bounded remediation, and throughput-safe execution.

## 1. Outcome

Build a durable, controlled self-improving harness around the existing render pipeline. The base image model is not retrained. Durable learning lives in versioned repository artifacts that both Claude Code and Codex consume through the same tools and manifest contract.

The harness must:

- learn transferable visual techniques from approved positive and negative images;
- preserve the approved pack intent, claim strings, product sources, and human gates;
- prohibit selectors based on brand, shop, SKU, listing ID, filename, claim text, or business value;
- improve QC so it detects truth, intent, and aesthetic failures and chooses one bounded remedy;
- avoid adding blocking review steps to normal listing completion;
- improve throughput without reusing final images across different insights, cropping classification images, lowering render quality, or enabling unsafe concurrent Codex artifact access.

## 2. Non-Goals

- Retraining or changing OpenAI model weights.
- Automatically inventing marketing strategy, claims, prices, bundles, or compliance facts.
- Copying an exemplar's product, logo, label, text, brand palette, or proprietary identity into another listing.
- Letting an LLM silently edit locked knowledge, activate global policy, or bypass the human render/posting gates.
- Using a single subjective numeric aesthetic score as a pass/fail authority.
- Reusing final rendered images as a cross-listing cache.
- Replacing native classification renders with crops or flat code composites.

## 3. Current Baseline

The repo already provides useful foundations:

- `agents/source/agents.json` is the canonical multi-platform agent source.
- `pack_render_art.json` carries append-only art direction while preserving the approved pack.
- `render_manifest.json` is the rolling render-state truth.
- render runs snapshot the pack, backend, and farm code.
- PRE-QC compares renders beside raw sources.
- `qc-judge` is independent from the render agent.
- `ledger/LESSON_LEDGER_IMG.md` records human-readable lessons.

The missing pieces are a structured exemplar registry, typed visual techniques, evidence-based policy states, manifest policy provenance, machine-readable QC, and bounded remedy routing.

One existing contract conflict must be removed before policy learning is enabled: documentation says source `negative` is immutable, while the resolver currently appends to that field. Learned execution negatives must use a resolver-owned field and must never mutate the approved source field.

## 4. Source Of Truth

Each domain has one canonical source. Generated mirrors are never edited manually.

### 4.1 Evidence

`knowledge/visual_harness/exemplars.json`

- Registry of approved positive and negative exemplar records.
- Stores provenance, context, scrub status, transferable observations, and allowed transfer fields.
- The original image path remains evidence; it is not attached to normal production renders.

`knowledge/visual_harness/observations.json`

- Structured observations distilled from exemplars and real render/QC outcomes.
- Multiple rerenders from the same listing, block, source hash, and root incident count as one independent trace.
- `ledger/LESSON_LEDGER_IMG.md` remains the readable audit log and links to observation IDs.

### 4.2 Techniques And Policy

`knowledge/visual_harness/techniques.json`

- Reusable visual techniques such as product prominence, camera, lighting, spacing, prop discipline, contact shadow, material rendering, and text hierarchy.
- Techniques describe intent and mechanics, not a specific brand look.

`knowledge/visual_harness/policy.json`

- Canonical versioned policy containing rule selectors, one typed effect per rule, evidence IDs, state, conflicts, and activation history.
- Allowed states: `OBSERVED`, `CANDIDATE`, `SHADOW`, `ACTIVE`, `QUARANTINED`.
- Only `ACTIVE` rules affect production prompts.
- Human approval is required for transition to `ACTIVE`.

`knowledge/visual_harness/qc_rubric.json`

- Canonical reason-code taxonomy, severity, kill conditions, and bounded remedy map.
- The rubric is generic and keyed by pack context, not product category or brand.

### 4.3 Generated Runtime Data

The resolver writes selected `technique_ids`, `rule_ids`, policy version, and policy hash into `pack_render_art.json`. The farm snapshots the exact policy and records the same provenance in the immutable run report and rolling manifest.

## 5. Exemplar Contract

An exemplar record contains:

- `exemplar_id` and immutable file hash;
- positive or negative classification;
- source provenance: date, listing, block, run, prompt hash, source hash, and output hash where available;
- generic context: section, archetype, topology, aspect, text mode, people presence, and risk class;
- scrub status for product identity, label, logo, overlay text, claim, price, and documents;
- transferable observations: camera, product occupancy, whitespace, lighting direction, contrast, prop density, hierarchy, material finish, grounding, and thumbnail behavior;
- `why_good` or failure symptom, root lever, and bounded action;
- `allowed_transfer`, explicitly listing fields that may influence a technique.

The visual-curator agent may inspect the original bitmap, but normal render jobs consume only the compiled typed technique. This prevents brand and claim leakage and keeps production latency independent of exemplar-library size.

## 6. Controlled Learning Loop

1. **Intake:** validate image existence/hash and create a draft exemplar record.
2. **Distill:** the visual-curator extracts intent, technique, and failure facts into typed fields. Identity and commercial content are marked non-transferable.
3. **Observe:** one trace creates an `OBSERVED` record only. It cannot alter production behavior.
4. **Candidate:** at least two independent root incidents supporting the same phenomenon and one-variable remedy create a `CANDIDATE`.
5. **Shadow:** the rule is evaluated against new packs and QC outcomes, but it does not alter production prompts. Shadow results are logged asynchronously and never block listing completion.
6. **Activate:** after successful independent holdout evidence, conflict lint, and human approval, the rule becomes `ACTIVE` and the policy version is bumped.
7. **Quarantine:** compliance conflict or two independent regressions disables the rule. The system fails closed rather than silently selecting another learned rule.

Policy precedence is fixed:

1. compliance, source, text, and human-gate locks;
2. product-only, classification, handheld, and other execution contracts;
3. active learned rules;
4. generic archetype defaults.

Two active rules that write different values to the same effect field cause lint `HOLD`. An LLM may explain the conflict but may not merge it.

## 7. Resolver Design

`tools/resolve_art_direction.py` remains the only component that adds aesthetic execution to an approved pack.

It will:

- load and schema-validate the active policy;
- derive generic block context from structured pack fields;
- select compatible techniques deterministically;
- reject selectors containing forbidden business or identity keys;
- apply learned effects only to resolver-owned fields;
- preserve prompt, source images, overlay strings, variants, aspect, and source negatives;
- emit selection provenance and conflict diagnostics;
- produce identical output for identical pack bytes and policy bytes.

The resolver must not inspect the exemplar bitmap at production time and must not call a model. Policy selection is local, deterministic, and expected to add negligible latency.

## 8. Agent Responsibilities

Canonical definitions stay in `agents/source/agents.json` and are generated to Claude and Codex.

### visual-curator

- Intake exemplar images and real QC lessons.
- Produce typed observations and technique proposals.
- Scrub non-transferable identity and commercial fields.
- Never activate policy or edit locked knowledge directly.

### pack-builder

- Continues to own approved marketing intent and prompt pack creation.
- Does not read the exemplar library or reinterpret learned aesthetic rules.

### render-inspector

- Runs resolver, lint, dry-run, render, export, and PRE-QC.
- Writes machine-readable preliminary QC reason codes.
- Applies only the highest-severity bounded remedy and enforces rerender caps.

### qc-judge

- Remains independent of render history and exemplar selection commentary.
- Reads final images, raw sources, approved pack, resolved intent/QC focus, and canonical rubric.
- Outputs a machine-readable verdict plus a concise human report.

### orchestrator

- Enforces human gates and routes failures.
- Does not perform the specialist review itself.
- Stops at READY-TO-POST; a human uploads to Shopee.

## 9. Intent-Aware QC

QC is categorical and ordered. A later aesthetic pass cannot override an earlier truth failure.

### R0 READY

Deterministic checks: manifest coverage, pack/run binding, source existence and hashes, PNG validity, final/export existence, dimensions, aspect, and selected variant.

### R1 TRUTH

Product count, source fidelity, bundle, compliance ceiling, net impression, and document truth. Failure is a kill condition.

### R2 TEXT_IDENTITY

Approved overlay text character-by-character, logo, label, printed product text, and prohibited extra text. Failure is a kill condition unless an approved front-swap or typeset route exists.

### R3 INTENT

Checks whether the image achieves the locked section intent, composition priority, and QC focus without re-auditing the marketing strategy.

### R4 AESTHETIC

Checks focal hierarchy, thumbnail readability, product prominence, camera/perspective, lighting consistency, material realism, grounding/contact shadow, spacing, prop discipline, human anatomy, and scene coherence.

### R5 SET_EXPORT

Checks role uniqueness, set coherence, complete slots, classification mapping, target dimensions, JPG constraints, and upload readiness.

Each failure emits a stable `reason_code`, severity, affected block, observed symptom, expected contract, and exactly one `root_lever`.

## 10. Bounded Dynamic Remediation

The remedy router chooses by reason code and available evidence:

- `CONTRACT_FAIL` -> repair data/tool; do not rerender.
- `COMPLIANCE_FAIL` -> HOLD for the locked-spec/human gate.
- `SOURCE_FIDELITY_FAIL` -> select a valid existing variant, front-swap, native rerender, or HOLD according to topology and source availability.
- `TEXT_FAIL` -> valid variant, typeset-safe fallback, or HOLD.
- `HUMAN_REALISM_FAIL` -> one anatomy/casting lever.
- `COMPOSITION_FAIL` -> one prominence/layout/negative-space lever.
- `STYLE_FAIL` -> one active technique or art-direction lever.
- `TIER3_WISH` -> PASS with backlog; do not open a polish loop.

Only the highest-severity unresolved reason is acted on per attempt. A block receives at most two targeted rerenders. When the same failure appears in two or more blocks, the listing is paused for one system-level pilot instead of rerendering every block blindly. After the cap, the result is fallback, HOLD, or NOT-POSTABLE.

This design limits delay: deterministic failures are caught before image generation, shadow learning is asynchronous, QC runs once per stage, and optional polish cannot block a postable listing.

## 11. Throughput Without Quality Loss

### Required correctness work

- Replace global "latest generated image" handoff with per-session artifact provenance.
- Record artifact path, session identity, and content hash; reject artifacts from another worker.
- Keep native Codex concurrency at `K=1` until parallel provenance tests pass.
- Strengthen task identity with raw content hashes, source order, requested size, pack/policy/backend/model/template hashes, and output revalidation.
- Write immutable per-attempt `render_runs/{run_id}/run_report.json`; retain `render_manifest.json` only as rolling resume state.

### Safe acceleration after isolation

- Validate `K=2` on collision tests and real pilots, then consider `K=3` only from measured evidence.
- Use staged priority scheduling: high-risk/key blocks first, then remaining blocks, without adding a new human gate.
- Route block types only for scheduling, timeout, source attachment, and prompt contract. Do not route to a lower-quality model.
- Compact static backend instructions only after A/B latency and QC validation.

### Classification images

- Continue dedicated native edit from full-resolution raw sources.
- Request the required square aspect natively and render product-only according to the pack.
- Never crop a gallery render into a classification image.
- Never warp a non-square source/output to square; mismatch is `HOLD`.
- Downscale a valid square native render with high-quality resampling for Shopee export.

No final-image cache is used across different insights. Reusable cache is limited to immutable product analysis such as content hashes, source order, shape/mask metadata, and OCR evidence; it cannot determine scene or composition.

## 12. Failure Safety

- Missing or invalid policy: resolver fails closed before render; it does not silently use partially parsed rules.
- No matching learned rule: use the existing generic archetype default.
- Policy conflict: lint `HOLD` with conflicting rule IDs.
- Wrong or changed raw source: content hash invalidates task and associated observation evidence.
- Missing render or raw during PRE-QC: hard error with expected/actual counts; no silent skip.
- Pack mismatch in post-processing: bind export and PRE-QC to the manifest snapshot, not a guessed pack filename.
- Non-square classification render: `HOLD`, no crop or warp.
- QC output malformed: `HOLD`, no rerender decision.

## 13. Verification Strategy

### Unit tests

- exemplar and observation schema validation;
- forbidden selector keys and identity leakage rejection;
- independent-trace counting and state transitions;
- one-effect-per-rule and conflict detection;
- deterministic resolver selection and policy hash propagation;
- source `negative` immutability;
- QC reason-code validation and remedy routing;
- rerender caps and `TIER3_WISH` non-blocking behavior;
- content-hash invalidation and output revalidation;
- PRE-QC completeness and manifest pack binding;
- non-square classification HOLD;
- parallel artifact provenance and cross-worker collision rejection.

### Integration tests

- sync agent configs and verify zero drift;
- resolve/lint/dry-run an existing listing with no active learned rules;
- activate a synthetic generic rule and prove only resolver-owned fields change;
- run machine QC against fixture outputs and verify bounded remedies;
- run two isolated fake workers and prove artifact ownership;
- compare pre/post policy output contracts without calling image generation.

### Real pilot

- Human selects a small positive/negative exemplar set.
- Intake and distill them without activation.
- Shadow-match against at least two independent listings.
- Human approves one one-variable rule.
- Render only representative high-risk blocks first.
- PRE-QC and independent qc-judge must pass before scaling the listing.

## 14. Acceptance Criteria

The design is complete when:

- Claude and Codex configs are generated from one canonical agent source with no drift;
- exemplar learning cannot select by brand/shop/SKU/listing/filename/claim text;
- production resolver uses only versioned `ACTIVE` policy and records exact provenance;
- source pack fields remain immutable and policy conflict fails closed;
- QC produces machine-readable ordered reason codes and one bounded action;
- optional aesthetic wishes cannot delay READY-TO-POST;
- classification images are native dedicated renders, never gallery crops or aspect warps;
- parallel rendering remains disabled until session artifact provenance is proven;
- all unit/integration tests pass and a gated real pilot completes through PRE-QC and qc-judge.
