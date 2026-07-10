implementation
- Added `tools/visual_harness.py` with stdlib-only `canonical_hash`, `load_json`, and minimal validators for exemplars, observations, techniques, and policy.
- Added canonical seed data files:
  - `knowledge/visual_harness/exemplars.json`
  - `knowledge/visual_harness/observations.json`
  - `knowledge/visual_harness/techniques.json`
  - `knowledge/visual_harness/policy.json`
- Added `tests/test_visual_harness.py` covering:
  - canonical hash key-order independence
  - UTF-8 JSON loading
  - list-root validation for exemplars / observations / techniques
  - policy rejection of forbidden selectors
  - policy enforcement of exactly one effect
  - policy enforcement of `ACTIVE` requiring `human_approved=true`
  - validation of the canonical seed files

RED command/output and expected failure reason
- Command:
  - `python -m unittest tests.test_visual_harness -v`
- Output:
```text
test_canonical_hash_is_key_order_independent (tests.test_visual_harness.VisualHarnessTests.test_canonical_hash_is_key_order_independent) ... ERROR
test_canonical_knowledge_files_validate (tests.test_visual_harness.VisualHarnessTests.test_canonical_knowledge_files_validate) ... ERROR
test_exemplars_validator_requires_list (tests.test_visual_harness.VisualHarnessTests.test_exemplars_validator_requires_list) ... ERROR
test_load_json_reads_utf8_object (tests.test_visual_harness.VisualHarnessTests.test_load_json_reads_utf8_object) ... ERROR
test_observations_validator_requires_list (tests.test_visual_harness.VisualHarnessTests.test_observations_validator_requires_list) ... ERROR
test_policy_active_requires_human_approval (tests.test_visual_harness.VisualHarnessTests.test_policy_active_requires_human_approval) ... ERROR
test_policy_rejects_forbidden_selector_and_multiple_effects (tests.test_visual_harness.VisualHarnessTests.test_policy_rejects_forbidden_selector_and_multiple_effects) ... ERROR
test_techniques_validator_requires_list (tests.test_visual_harness.VisualHarnessTests.test_techniques_validator_requires_list) ... ERROR

FileNotFoundError: [Errno 2] No such file or directory: 'D:\\LISTING AUDIT_FIX\\CLIS_LISTING\\tools\\visual_harness.py'

FAILED (errors=8)
```
- Expected failure reason:
  - RED failed because `tools/visual_harness.py` did not exist yet, which confirmed the tests were actually exercising missing functionality rather than passing against pre-existing behavior.

GREEN/final suite command/output
- Focused GREEN command:
  - `python -m unittest tests.test_visual_harness -v`
- Focused GREEN output:
```text
Ran 8 tests in 0.014s

OK
```
- Final suite command:
  - `python -m unittest discover -s tests -v`
- Final suite output:
```text
Ran 39 tests in 0.149s

OK
```

files changed
- `tools/visual_harness.py`
- `tests/test_visual_harness.py`
- `knowledge/visual_harness/exemplars.json`
- `knowledge/visual_harness/observations.json`
- `knowledge/visual_harness/techniques.json`
- `knowledge/visual_harness/policy.json`

self-review/concerns
- Scope was kept intentionally minimal per brief: validators currently enforce root document shape plus the explicit policy invariants from Task 1.
- No production resolver integration was added.
- No selector logic was introduced for brand/shop/SKU/listing/filename/claim/price/business value beyond explicit rejection in policy validation.
- Potential next-task expansion area: per-item schema validation and cross-reference checks between `policy.evidence_ids`, observations, techniques, and exemplars. Not included here to avoid broadening scope.

fix-update-2026-07-10
- Tightened `validate_policy` in `tools/visual_harness.py` to enforce a catalog-agnostic typed effect schema: `effect`, `value`, and `ratio` are required; unknown effect keys are rejected; empty strings, bool-as-number, and out-of-range ratios fail closed.
- Added `load_policy(path)` semantics: `None` returns `None`; missing configured paths still raise `FileNotFoundError`; invalid JSON or invalid policy schema raises `ValueError`.
- Updated UTF-8 coverage to use actual Vietnamese text: `quan sát tiếng Việt`.

RED output
```text
test_canonical_hash_is_key_order_independent (tests.test_visual_harness.VisualHarnessTests.test_canonical_hash_is_key_order_independent) ... ok
test_canonical_knowledge_files_validate (tests.test_visual_harness.VisualHarnessTests.test_canonical_knowledge_files_validate) ... ok
test_exemplars_validator_requires_list (tests.test_visual_harness.VisualHarnessTests.test_exemplars_validator_requires_list) ... ok
test_load_json_reads_utf8_object (tests.test_visual_harness.VisualHarnessTests.test_load_json_reads_utf8_object) ... ok
test_load_policy_invalid_json_or_schema_raises_valueerror (tests.test_visual_harness.VisualHarnessTests.test_load_policy_invalid_json_or_schema_raises_valueerror) ... ERROR
test_load_policy_missing_path_raises_filenotfounderror (tests.test_visual_harness.VisualHarnessTests.test_load_policy_missing_path_raises_filenotfounderror) ... ERROR
test_load_policy_none_returns_none (tests.test_visual_harness.VisualHarnessTests.test_load_policy_none_returns_none) ... ERROR
test_observations_validator_requires_list (tests.test_visual_harness.VisualHarnessTests.test_observations_validator_requires_list) ... ok
test_policy_accepts_typed_effect_schema (tests.test_visual_harness.VisualHarnessTests.test_policy_accepts_typed_effect_schema) ... FAIL
test_policy_active_requires_human_approval (tests.test_visual_harness.VisualHarnessTests.test_policy_active_requires_human_approval) ... ok
test_policy_rejects_forbidden_selector_and_unknown_effect_keys (tests.test_visual_harness.VisualHarnessTests.test_policy_rejects_forbidden_selector_and_unknown_effect_keys) ... FAIL
test_policy_rejects_invalid_typed_effect_schema (tests.test_visual_harness.VisualHarnessTests.test_policy_rejects_invalid_typed_effect_schema) ... FAIL
test_techniques_validator_requires_list (tests.test_visual_harness.VisualHarnessTests.test_techniques_validator_requires_list) ... ok

======================================================================
ERROR: test_load_policy_invalid_json_or_schema_raises_valueerror (tests.test_visual_harness.VisualHarnessTests.test_load_policy_invalid_json_or_schema_raises_valueerror)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "D:\LISTING AUDIT_FIX\CLIS_LISTING\tests\test_visual_harness.py", line 52, in test_load_policy_invalid_json_or_schema_raises_valueerror
    self.mod.load_policy(invalid_json)
    ^^^^^^^^^^^^^^^^^^^^
AttributeError: module 'visual_harness' has no attribute 'load_policy'

ERROR: test_load_policy_missing_path_raises_filenotfounderror (tests.test_visual_harness.VisualHarnessTests.test_load_policy_missing_path_raises_filenotfounderror)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "D:\LISTING AUDIT_FIX\CLIS_LISTING\tests\test_visual_harness.py", line 44, in test_load_policy_missing_path_raises_filenotfounderror
    self.mod.load_policy(missing)
    ^^^^^^^^^^^^^^^^^^^^
AttributeError: module 'visual_harness' has no attribute 'load_policy'

ERROR: test_load_policy_none_returns_none (tests.test_visual_harness.VisualHarnessTests.test_load_policy_none_returns_none)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "D:\LISTING AUDIT_FIX\CLIS_LISTING\tests\test_visual_harness.py", line 38, in test_load_policy_none_returns_none
    self.assertIsNone(self.mod.load_policy(None))
                      ^^^^^^^^^^^^^^^^^^^^
AttributeError: module 'visual_harness' has no attribute 'load_policy'

FAIL: test_policy_accepts_typed_effect_schema (tests.test_visual_harness.VisualHarnessTests.test_policy_accepts_typed_effect_schema)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "D:\LISTING AUDIT_FIX\CLIS_LISTING\tests\test_visual_harness.py", line 132, in test_policy_accepts_typed_effect_schema
    self.assertEqual(self.mod.validate_policy(policy), [])
    ~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
AssertionError: Lists differ: ['rules[0] must have exactly one effect'] != []

First list contains 1 additional elements.
First extra element 0:
'rules[0] must have exactly one effect'

- ['rules[0] must have exactly one effect']
+ []

FAIL: test_policy_rejects_forbidden_selector_and_unknown_effect_keys (tests.test_visual_harness.VisualHarnessTests.test_policy_rejects_forbidden_selector_and_unknown_effect_keys)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "D:\LISTING AUDIT_FIX\CLIS_LISTING\tests\test_visual_harness.py", line 115, in test_policy_rejects_forbidden_selector_and_unknown_effect_keys
    self.assertTrue(any("unknown effect keys" in e for e in errors))
    ~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
AssertionError: False is not true

FAIL: test_policy_rejects_invalid_typed_effect_schema (tests.test_visual_harness.VisualHarnessTests.test_policy_rejects_invalid_typed_effect_schema)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "D:\LISTING AUDIT_FIX\CLIS_LISTING\tests\test_visual_harness.py", line 155, in test_policy_rejects_invalid_typed_effect_schema
    self.assertTrue(any("effect must be a nonempty string" in e for e in errors))
    ~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
AssertionError: False is not true

----------------------------------------------------------------------
Ran 13 tests in 0.019s

FAILED (failures=3, errors=3)
```

GREEN output
```text
test_canonical_hash_is_key_order_independent (tests.test_visual_harness.VisualHarnessTests.test_canonical_hash_is_key_order_independent) ... ok
test_canonical_knowledge_files_validate (tests.test_visual_harness.VisualHarnessTests.test_canonical_knowledge_files_validate) ... ok
test_exemplars_validator_requires_list (tests.test_visual_harness.VisualHarnessTests.test_exemplars_validator_requires_list) ... ok
test_load_json_reads_utf8_object (tests.test_visual_harness.VisualHarnessTests.test_load_json_reads_utf8_object) ... ok
test_load_policy_invalid_json_or_schema_raises_valueerror (tests.test_visual_harness.VisualHarnessTests.test_load_policy_invalid_json_or_schema_raises_valueerror) ... ok
test_load_policy_missing_path_raises_filenotfounderror (tests.test_visual_harness.VisualHarnessTests.test_load_policy_missing_path_raises_filenotfounderror) ... ok
test_load_policy_none_returns_none (tests.test_visual_harness.VisualHarnessTests.test_load_policy_none_returns_none) ... ok
test_observations_validator_requires_list (tests.test_visual_harness.VisualHarnessTests.test_observations_validator_requires_list) ... ok
test_policy_accepts_typed_effect_schema (tests.test_visual_harness.VisualHarnessTests.test_policy_accepts_typed_effect_schema) ... ok
test_policy_active_requires_human_approval (tests.test_visual_harness.VisualHarnessTests.test_policy_active_requires_human_approval) ... ok
test_policy_rejects_forbidden_selector_and_unknown_effect_keys (tests.test_visual_harness.VisualHarnessTests.test_policy_rejects_forbidden_selector_and_unknown_effect_keys) ... ok
test_policy_rejects_invalid_typed_effect_schema (tests.test_visual_harness.VisualHarnessTests.test_policy_rejects_invalid_typed_effect_schema) ... ok
test_techniques_validator_requires_list (tests.test_visual_harness.VisualHarnessTests.test_techniques_validator_requires_list) ... ok

----------------------------------------------------------------------
Ran 13 tests in 0.017s

OK
```

Full suite
```text
Ran 44 tests in 0.155s

OK
```
