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
        if not isinstance(effects, dict) or len(effects) != 1:
            errors.append(prefix + " must have exactly one effect")
        state = rule.get("state")
        if state not in POLICY_STATES:
            errors.append(prefix + " invalid state")
        if state == "ACTIVE" and rule.get("human_approved") is not True:
            errors.append(prefix + " ACTIVE requires human_approved=true")
    return errors
