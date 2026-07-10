# -*- coding: utf-8 -*-
# pack_lint.py — VALIDATE pack.json theo CONTRACT render pipeline (Phase 1).
# Bảo đảm mọi pack vào render_farm cùng hình dạng. Chạy trước dry-run/real.
# Dùng: python tools/pack_lint.py --pack listings/{id}/pack/pack_render.json --src listings/{id}/raw [--strict]
# Exit 0 = OK; exit 1 = có ERR (hoặc WARN nếu --strict).
import argparse, json, os, re, sys
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ASPECTS = {"1:1", "3:4", "4:3"}
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
CONFLICT_KEYS = {"conflicts", "conflict_diagnostics", "unresolved_conflicts", "policy_conflicts"}
RESERVED_QC_KEYS = {"qc_report", "qc_findings", "ordered_reason_codes", "selected_remedy", "verdict"}

def _safe_source_path(src, filename):
    if not filename or os.path.isabs(filename):
        return None
    norm = os.path.normpath(filename)
    if norm.startswith("..") or os.path.sep in norm or (os.path.altsep and os.path.altsep in norm):
        return None
    return os.path.join(src, norm)

def _is_sorted_unique_strings(values):
    if not isinstance(values, list):
        return False
    if any(not isinstance(item, str) or not item.strip() for item in values):
        return False
    return values == sorted(set(values))

def _has_unresolved_conflicts(value):
    if not isinstance(value, dict):
        return False
    return any(value.get(key) for key in CONFLICT_KEYS)

def _has_learned_effects(blocks):
    for block in blocks:
        if not isinstance(block, dict):
            continue
        art_direction = block.get("art_direction")
        if isinstance(art_direction, dict) and art_direction.get("learned_effects"):
            return True
    return False

def _validate_no_reserved_qc_keys(value, where, errs):
    if not isinstance(value, dict):
        return
    for key in sorted(set(value) & RESERVED_QC_KEYS):
        errs.append("%s contains reserved QC key: %s" % (where, key))

def _validate_art_direction_meta(d, errs):
    meta_present = "art_direction_meta" in d
    blocks = d.get("blocks") if isinstance(d.get("blocks"), list) else []
    if not meta_present:
        if _has_learned_effects(blocks):
            errs.append("art_direction.learned_effects missing policy provenance")
        return None

    meta = d.get("art_direction_meta")
    if not isinstance(meta, dict):
        errs.append("art_direction_meta must be object")
        return None

    if not isinstance(meta.get("mode"), str) or not meta.get("mode").strip():
        errs.append("art_direction_meta.mode must be nonempty string")

    if _has_unresolved_conflicts(meta):
        errs.append("art_direction_meta has unresolved conflict diagnostics")

    policy_hash_present = "policy_hash" in meta
    policy_version_present = "policy_version" in meta
    rule_ids_present = "rule_ids" in meta
    technique_ids_present = "technique_ids" in meta
    policy_hash = meta.get("policy_hash")
    policy_version = meta.get("policy_version")
    rule_ids = meta.get("rule_ids")
    technique_ids = meta.get("technique_ids")
    learned_effects = _has_learned_effects(blocks)

    if not any((policy_hash_present, policy_version_present, rule_ids_present, technique_ids_present)):
        if learned_effects:
            errs.append("art_direction.learned_effects missing policy provenance")
        return meta

    explicit_none = (
        policy_hash_present and policy_hash is None
        and policy_version_present and policy_version is None
        and rule_ids_present and rule_ids == []
        and technique_ids_present and technique_ids == []
    )
    if explicit_none:
        if learned_effects:
            errs.append("art_direction.learned_effects missing policy provenance")
        return meta

    real_policy_hash = isinstance(policy_hash, str) and bool(HEX64_RE.match(policy_hash))
    real_policy_version = isinstance(policy_version, str) and bool(policy_version.strip())
    if not real_policy_hash:
        errs.append("art_direction_meta.policy_hash malformed")
    if not real_policy_version:
        errs.append("art_direction_meta.policy_version must be nonempty string with real policy")
    for key, values in (("rule_ids", rule_ids), ("technique_ids", technique_ids)):
        if not _is_sorted_unique_strings(values):
            errs.append("art_direction_meta.%s must be sorted unique string list" % key)
    if (rule_ids or technique_ids or learned_effects) and not (real_policy_hash and real_policy_version):
        errs.append("art_direction_meta has policy provenance fields without real policy provenance")

    return meta

def _validate_learned_effects(tag, learned_effects, meta, errs):
    if not isinstance(learned_effects, dict):
        errs.append("%s art_direction.learned_effects must be object" % tag)
        return
    if not meta or not isinstance(meta.get("policy_hash"), str) or not HEX64_RE.match(meta.get("policy_hash", "")) or not isinstance(meta.get("policy_version"), str):
        errs.append("%s art_direction.learned_effects missing policy provenance" % tag)
    for effect_name, descriptor in learned_effects.items():
        if not isinstance(effect_name, str) or not effect_name.strip():
            errs.append("%s art_direction.learned_effects key must be nonempty string" % tag)
            continue
        if not isinstance(descriptor, dict):
            errs.append("%s art_direction.learned_effects.%s must be object" % (tag, effect_name))
            continue
        unknown = sorted(set(descriptor) - {"value", "ratio"})
        if unknown:
            errs.append("%s art_direction.learned_effects.%s unknown keys: %s" % (tag, effect_name, ", ".join(unknown)))
        value = descriptor.get("value")
        if not isinstance(value, str) or not value.strip():
            errs.append("%s art_direction.learned_effects.%s.value must be nonempty string" % (tag, effect_name))
        ratio = descriptor.get("ratio")
        if isinstance(ratio, bool) or not isinstance(ratio, (int, float)) or not 0 <= ratio <= 1:
            errs.append("%s art_direction.learned_effects.%s.ratio must be number 0..1" % (tag, effect_name))

def _validate_art_direction(tag, art_direction, meta, errs):
    if not isinstance(art_direction, dict):
        errs.append("%s art_direction must be object" % tag)
        return
    _validate_no_reserved_qc_keys(art_direction, "%s art_direction" % tag, errs)
    if _has_unresolved_conflicts(art_direction):
        errs.append("%s art_direction has unresolved conflict diagnostics" % tag)
    if "execution_negative" in art_direction and not isinstance(art_direction.get("execution_negative"), str):
        errs.append("%s art_direction.execution_negative must be string" % tag)
    if "learned_effects" in art_direction:
        _validate_learned_effects(tag, art_direction.get("learned_effects"), meta, errs)
    if "qc_focus" in art_direction:
        qc_focus = art_direction.get("qc_focus")
        if not isinstance(qc_focus, list) or any(not isinstance(item, str) or not item.strip() for item in qc_focus):
            errs.append("%s art_direction.qc_focus must be string list" % tag)
    if "risk_level" in art_direction and not isinstance(art_direction.get("risk_level"), str):
        errs.append("%s art_direction.risk_level must be string" % tag)
    if "risk" in art_direction and not isinstance(art_direction.get("risk"), str):
        errs.append("%s art_direction.risk must be string" % tag)

def lint_pack(pack_path, src_dir, allow_empty_source=False):
    errs, warns = [], []
    try:
        with open(pack_path, encoding="utf-8") as f:
            d = json.load(f)
    except Exception as e:
        return ["pack không parse JSON: %s" % e], [], 0
    if not isinstance(d, dict):
        return ["pack phải là object {listing, blocks}"], [], 0

    _validate_no_reserved_qc_keys(d, "pack", errs)
    if not d.get("listing"):
        errs.append("thiếu 'listing'")
    blocks = d.get("blocks")
    if not isinstance(blocks, list) or not blocks:
        return ["'blocks' rỗng/không phải list"], [], 0

    art_meta = _validate_art_direction_meta(d, errs)

    seen = set()
    for i, b in enumerate(blocks):
        if not isinstance(b, dict):
            errs.append("block[%s] must be object" % i)
            continue
        _validate_no_reserved_qc_keys(b, "block[%s]" % (b.get("id") or b.get("block") or i), errs)
        bid = str(b.get("id") or b.get("block") or "")
        tag = "block[%s]" % (bid or i)
        if not bid:
            errs.append("%s thiếu id" % tag)
        if bid and bid in seen:
            errs.append("%s id TRÙNG" % tag)
        seen.add(bid)
        if not (b.get("prompt") or "").strip():
            errs.append("%s prompt RỖNG" % tag)
        if b.get("aspect", "1:1") not in ASPECTS:
            errs.append("%s aspect lạ: %s" % (tag, b.get("aspect")))
        if "x" not in str(b.get("output", "")).lower():
            warns.append("%s output không dạng WxH: %s" % (tag, b.get("output")))
        si = b.get("source_images")
        if si is None:
            errs.append("%s THIẾU key source_images" % tag)
        elif not si:
            msg = "%s source_images RỖNG -> composite sẽ BỊA nhãn" % tag
            (warns if allow_empty_source else errs).append(msg)
        elif not isinstance(si, list):
            errs.append("%s source_images không phải list" % tag)
        else:
            for s in si:
                if not isinstance(s, dict):
                    errs.append("%s source_images item không phải object" % tag)
                    continue
                f = s.get("file", "")
                fp = _safe_source_path(src_dir, f)
                if not fp:
                    errs.append("%s source_images path không hợp lệ: '%s'" % (tag, f))
                elif not os.path.isfile(fp):
                    errs.append("%s source_images KHÔNG có trong raw: '%s'" % (tag, f))
        if not isinstance(b.get("variants", []), list):
            errs.append("%s variants không phải list" % tag)

    for i, b in enumerate(blocks):
        if isinstance(b, dict) and "art_direction" in b:
            bid = str(b.get("id") or b.get("block") or "")
            tag = "block[%s]" % (bid or i)
            _validate_art_direction(tag, b.get("art_direction"), art_meta, errs)

    return errs, warns, len(blocks)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack", required=True)
    ap.add_argument("--src", required=True)
    ap.add_argument("--strict", action="store_true", help="WARN cũng fail")
    ap.add_argument("--allow-empty-source", action="store_true", help="cho phép block không có source_images (decorative only)")
    a = ap.parse_args()

    errs, warns, nblocks = lint_pack(a.pack, a.src, allow_empty_source=a.allow_empty_source)
    for w in warns:
        print("WARN  " + w)
    for e in errs:
        print("ERR   " + e)
    print("\npack_lint: %d block · %d ERR · %d WARN" % (nblocks, len(errs), len(warns)))
    if errs or (a.strict and warns):
        sys.exit(1)
    print("PACK OK (contract hợp lệ)")

if __name__ == "__main__":
    main()
