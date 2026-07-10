import argparse
import copy
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path


POLICY_STATES = {"OBSERVED", "CANDIDATE", "SHADOW", "ACTIVE", "QUARANTINED"}
FORBIDDEN_SELECTOR_KEYS = {
    "brand",
    "shop",
    "sku",
    "listing",
    "listing_id",
    "filename",
    "claim",
    "claim_text",
    "price",
    "business_value",
}
ALLOWED_EFFECT_KEYS = {"effect", "value", "ratio"}
ALLOWED_PROMOTION_STATES = {
    "OBSERVED": {"CANDIDATE"},
    "CANDIDATE": {"SHADOW", "QUARANTINED"},
    "SHADOW": {"ACTIVE", "QUARANTINED"},
    "ACTIVE": {"QUARANTINED"},
    "QUARANTINED": set(),
}


def canonical_hash(value):
    raw = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def independent_trace_key(observation):
    fields = ("listing_id", "block_id", "source_hash", "root_incident")
    return canonical_hash({field: observation.get(field) for field in fields})


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _ensure_list_root(data, key):
    if not isinstance(data, dict):
        raise ValueError(key + " document must be an object")
    if not isinstance(data.get(key), list):
        raise ValueError(key + " must be a list")
    return data[key]


def _resolve_within_root(root, relative_path):
    root_path = Path(root).resolve()
    candidate = (root_path / relative_path).resolve()
    try:
        candidate.relative_to(root_path)
    except ValueError as exc:
        raise ValueError("exemplar image must exist under root") from exc
    return candidate


def intake_exemplar(registry, record, root):
    result = copy.deepcopy(registry)
    exemplars = _ensure_list_root(result, "exemplars")
    exemplar_id = record.get("exemplar_id")
    if any(item.get("exemplar_id") == exemplar_id for item in exemplars):
        raise ValueError("duplicate exemplar_id: %s" % exemplar_id)

    image = _resolve_within_root(root, record["image_path"])
    if not image.is_file():
        raise ValueError("exemplar image must exist under root")

    item = copy.deepcopy(record)
    item["file_hash"] = hashlib.sha256(image.read_bytes()).hexdigest()
    exemplars.append(item)
    return result


def write_json_atomic(path, value):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        dir=str(target.parent),
        prefix=target.name + ".",
        suffix=".tmp",
        text=True,
    )
    temp_path = Path(temp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, target)
    except Exception:
        try:
            temp_path.unlink()
        except FileNotFoundError:
            pass
        raise


def append_observation(store, observation):
    result = copy.deepcopy(store)
    observations = _ensure_list_root(result, "observations")
    observation_id = observation.get("observation_id")
    if any(item.get("observation_id") == observation_id for item in observations):
        raise ValueError("duplicate observation_id: %s" % observation_id)

    observations.append(copy.deepcopy(observation))
    return result


def promote_rule(policy, rule_id, observations, target_state, human_approved=False):
    result = copy.deepcopy(policy)
    rules = _ensure_list_root(result, "rules")
    schema_errors = validate_policy(result)
    if schema_errors:
        raise ValueError("; ".join(schema_errors))
    rule = next((item for item in rules if item.get("rule_id") == rule_id), None)
    if rule is None:
        raise ValueError("unknown rule_id: %s" % rule_id)

    current_state = rule.get("state")
    evidence_ids = rule.get("evidence_ids", [])
    evidence = [
        item
        for item in observations.get("observations", [])
        if item.get("observation_id") in evidence_ids
    ]
    if len({independent_trace_key(item) for item in evidence}) < 2:
        raise ValueError("at least two independent traces required")
    if target_state == "ACTIVE" and human_approved is not True:
        raise ValueError("human approval required")

    allowed_states = ALLOWED_PROMOTION_STATES.get(current_state, set())
    if target_state not in allowed_states:
        raise ValueError("invalid transition: %s -> %s" % (current_state, target_state))

    rule["state"] = target_state
    rule["human_approved"] = bool(human_approved) if target_state == "ACTIVE" else False
    post_errors = validate_policy(result)
    if post_errors:
        raise ValueError("; ".join(post_errors))
    return result


def load_policy(path):
    if path is None:
        return None
    try:
        data = load_json(path)
    except json.JSONDecodeError as exc:
        raise ValueError("invalid policy JSON") from exc
    errors = validate_policy(data)
    if errors:
        raise ValueError("; ".join(errors))
    return data


def _validate_root_list(data, key):
    if not isinstance(data, dict):
        return [key + " document must be an object"]
    if not isinstance(data.get("schema_version"), str):
        return ["schema_version must be a string"]
    if not isinstance(data.get(key), list):
        return [key + " must be a list"]
    return []


def validate_exemplars(data):
    return _validate_root_list(data, "exemplars")


def validate_observations(data):
    return _validate_root_list(data, "observations")


def validate_techniques(data):
    return _validate_root_list(data, "techniques")


def validate_policy(data):
    errors = _validate_root_list(data, "rules")
    if errors:
        return errors

    for index, rule in enumerate(data["rules"]):
        prefix = "rules[%d]" % index
        if not isinstance(rule, dict):
            errors.append(prefix + " must be an object")
            continue
        selector = rule.get("selector", {})
        if not isinstance(selector, dict):
            errors.append(prefix + " selector must be an object")
        else:
            forbidden = sorted(set(selector) & FORBIDDEN_SELECTOR_KEYS)
            if forbidden:
                errors.append(
                    "%s forbidden selector keys: %s" % (prefix, ", ".join(forbidden))
                )
        effects = rule.get("effects", {})
        if not isinstance(effects, dict):
            errors.append(prefix + " effects must be an object")
        else:
            effect_keys = set(effects)
            unknown_keys = sorted(effect_keys - ALLOWED_EFFECT_KEYS)
            if unknown_keys:
                errors.append(
                    "%s unknown effect keys: %s" % (prefix, ", ".join(unknown_keys))
                )
            missing_keys = sorted(ALLOWED_EFFECT_KEYS - effect_keys)
            if missing_keys:
                errors.append(
                    "%s missing effect keys: %s" % (prefix, ", ".join(missing_keys))
                )
            effect = effects.get("effect")
            if not isinstance(effect, str) or not effect.strip():
                errors.append(prefix + " effect must be a nonempty string")
            value = effects.get("value")
            if not isinstance(value, str) or not value.strip():
                errors.append(prefix + " value must be a nonempty string")
            ratio = effects.get("ratio")
            if isinstance(ratio, bool) or not isinstance(ratio, (int, float)):
                errors.append(prefix + " ratio must be a number between 0 and 1")
            elif not 0 <= ratio <= 1:
                errors.append(prefix + " ratio must be a number between 0 and 1")
        state = rule.get("state")
        if state not in POLICY_STATES:
            errors.append(prefix + " invalid state")
        if state == "ACTIVE" and rule.get("human_approved") is not True:
            errors.append(prefix + " ACTIVE requires human_approved=true")
    return errors


def _raise_for_policy_errors(policy):
    errors = validate_policy(policy)
    if errors:
        raise ValueError("; ".join(errors))


def _sorted_rule_ids(rules):
    return sorted(rules, key=lambda rule: str(rule.get("rule_id", "")))


def select_active_rules(policy, context):
    _raise_for_policy_errors(policy)
    if not isinstance(context, dict):
        raise ValueError("context must be an object")

    selected = []
    for rule in policy.get("rules", []):
        if not isinstance(rule, dict):
            continue
        if rule.get("state") != "ACTIVE" or rule.get("human_approved") is not True:
            continue
        selector = rule.get("selector", {})
        if all(context.get(key) == value for key, value in selector.items()):
            selected.append(copy.deepcopy(rule))
    return _sorted_rule_ids(selected)


def _effect_descriptor(effect):
    return {
        "value": effect.get("value"),
        "ratio": effect.get("ratio"),
    }


def compile_effects(rules):
    if not isinstance(rules, list):
        raise ValueError("rules must be a list")

    for index, rule in enumerate(rules):
        prefix = "rules[%d]" % index
        if not isinstance(rule, dict):
            raise ValueError(prefix + " must be an object")
        rule_id = rule.get("rule_id")
        if not isinstance(rule_id, str) or not rule_id.strip():
            raise ValueError(prefix + " rule_id must be a nonempty string")
        effects = rule.get("effects")
        if not isinstance(effects, dict):
            raise ValueError(prefix + " effects must be an object")
        effect_keys = set(effects)
        unknown_keys = sorted(effect_keys - ALLOWED_EFFECT_KEYS)
        if unknown_keys:
            raise ValueError("%s unknown effect keys: %s" % (prefix, ", ".join(unknown_keys)))
        missing_keys = sorted(ALLOWED_EFFECT_KEYS - effect_keys)
        if missing_keys:
            raise ValueError("%s missing effect keys: %s" % (prefix, ", ".join(missing_keys)))
        effect = effects.get("effect")
        if not isinstance(effect, str) or not effect.strip():
            raise ValueError(prefix + " effect must be a nonempty string")
        value = effects.get("value")
        if not isinstance(value, str) or not value.strip():
            raise ValueError(prefix + " value must be a nonempty string")
        ratio = effects.get("ratio")
        if isinstance(ratio, bool) or not isinstance(ratio, (int, float)):
            raise ValueError(prefix + " ratio must be a number between 0 and 1")
        if not 0 <= ratio <= 1:
            raise ValueError(prefix + " ratio must be a number between 0 and 1")

    effect_state = {}
    for rule in _sorted_rule_ids(rules):
        effects = rule.get("effects", {})
        effect_name = effects.get("effect")
        descriptor = _effect_descriptor(effects)
        rule_id = str(rule.get("rule_id", ""))
        state = effect_state.get(effect_name)
        if state is None:
            effect_state[effect_name] = {
                "descriptor": descriptor,
                "rule_ids": [rule_id],
                "conflict": False,
                "conflicting_descriptors": [],
            }
            continue
        if state["conflict"]:
            state["rule_ids"].append(rule_id)
            if descriptor not in state["conflicting_descriptors"]:
                state["conflicting_descriptors"].append(descriptor)
            continue
        if state["descriptor"] == descriptor:
            state["rule_ids"].append(rule_id)
            continue
        state["conflict"] = True
        state["rule_ids"].append(rule_id)
        state["conflicting_descriptors"] = [state["descriptor"], descriptor]

    compiled = {}
    conflicts = []
    for effect_name in sorted(effect_state):
        state = effect_state[effect_name]
        if state["conflict"]:
            conflicts.append(
                {
                    "effect": effect_name,
                    "rule_ids": sorted(state["rule_ids"]),
                    "values": sorted(
                        state["conflicting_descriptors"],
                        key=canonical_hash,
                    ),
                }
            )
            continue
        compiled[effect_name] = state["descriptor"]
    return compiled, conflicts


def validate_policy_evidence(policy, observations):
    errors = []
    observation_map = {
        item.get("observation_id"): item
        for item in observations.get("observations", [])
        if isinstance(item, dict)
    }
    for index, rule in enumerate(policy.get("rules", [])):
        prefix = "rules[%d]" % index
        if not isinstance(rule, dict):
            errors.append(prefix + " must be an object")
            continue
        if rule.get("state") != "ACTIVE":
            continue
        if rule.get("human_approved") is not True:
            errors.append(prefix + " ACTIVE requires human_approved=true")
        evidence_ids = rule.get("evidence_ids", [])
        missing_ids = [evidence_id for evidence_id in evidence_ids if evidence_id not in observation_map]
        if missing_ids:
            errors.append(
                "%s ACTIVE evidence_ids missing from observations: %s"
                % (prefix, ", ".join(sorted({str(item) for item in missing_ids})))
            )
        evidence = [observation_map[evidence_id] for evidence_id in evidence_ids if evidence_id in observation_map]
        if len({independent_trace_key(item) for item in evidence}) < 2:
            errors.append(prefix + " ACTIVE requires at least two independent traces")
    return errors


def validate_cli(root):
    root_path = Path(root)
    errors = []
    exemplars = load_json(root_path / "exemplars.json")
    observations = load_json(root_path / "observations.json")
    techniques = load_json(root_path / "techniques.json")
    policy = load_json(root_path / "policy.json")

    for label, data, validator in (
        ("exemplars", exemplars, validate_exemplars),
        ("observations", observations, validate_observations),
        ("techniques", techniques, validate_techniques),
        ("policy", policy, validate_policy),
    ):
        validation_errors = validator(data)
        if validation_errors:
            errors.extend("%s invalid: %s" % (label, error) for error in validation_errors)

    evidence_errors = validate_policy_evidence(policy, observations)
    if evidence_errors:
        errors.extend("policy evidence invalid: %s" % error for error in evidence_errors)

    return errors


def _parse_json_arg(raw, label):
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("invalid %s JSON" % label) from exc


def intake_cli(root, record_raw, image_root):
    root_path = Path(root)
    registry_path = root_path / "exemplars.json"
    registry = load_json(registry_path)
    record = _parse_json_arg(record_raw, "record")
    updated = intake_exemplar(registry, record, image_root)
    write_json_atomic(registry_path, updated)


def observe_cli(root, record_raw):
    root_path = Path(root)
    observations_path = root_path / "observations.json"
    observations = load_json(observations_path)
    record = _parse_json_arg(record_raw, "record")
    updated = append_observation(observations, record)
    write_json_atomic(observations_path, updated)


def promote_cli(root, rule_id, state, approve_active):
    root_path = Path(root)
    policy_path = root_path / "policy.json"
    policy = load_json(policy_path)
    observations = load_json(root_path / "observations.json")
    updated = promote_rule(policy, rule_id, observations, state, human_approved=approve_active)
    write_json_atomic(policy_path, updated)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="visual_harness")
    subparsers = parser.add_subparsers(dest="command", required=True)
    validate_parser = subparsers.add_parser("validate")
    validate_parser.add_argument("--root", required=True)
    intake_parser = subparsers.add_parser("intake")
    intake_parser.add_argument("--root", required=True)
    intake_parser.add_argument("--record", required=True)
    intake_parser.add_argument("--image-root", required=True)
    observe_parser = subparsers.add_parser("observe")
    observe_parser.add_argument("--root", required=True)
    observe_parser.add_argument("--record", required=True)
    promote_parser = subparsers.add_parser("promote")
    promote_parser.add_argument("--root", required=True)
    promote_parser.add_argument("--rule-id", required=True)
    promote_parser.add_argument("--state", required=True, choices=("SHADOW", "ACTIVE", "QUARANTINED"))
    promote_parser.add_argument("--approve-active", action="store_true")
    args = parser.parse_args(argv)

    try:
        if args.command == "validate":
            errors = validate_cli(args.root)
            if errors:
                print("\n".join(errors), file=sys.stderr)
                return 1
        elif args.command == "intake":
            intake_cli(args.root, args.record, args.image_root)
        elif args.command == "observe":
            observe_cli(args.root, args.record)
        elif args.command == "promote":
            promote_cli(args.root, args.rule_id, args.state, args.approve_active)
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
