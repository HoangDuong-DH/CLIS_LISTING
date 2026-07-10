import hashlib
import json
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


def canonical_hash(value):
    raw = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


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
