# -*- coding: utf-8 -*-
"""Resolve pack prompts into stronger art-directed render prompts.

This tool does not decide marketing strategy. It reads an already-approved
render pack, preserves the business/content contract, and appends visual
execution guidance for the native image backend.
"""

import argparse
import copy
import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.visual_harness import canonical_hash, compile_effects, load_policy, select_active_rules


ART_DIRECTION_MARKER = "ART DIRECTION (aesthetic execution; preserve the approved marketing intent):"


try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


ARCHETYPES = {
    "premium-clean": {
        "intent": "premium product hero with clean e-commerce readability",
        "mood": "fresh, credible, polished, not sterile",
        "composition_priority": ["product hero", "readable headline", "brand trust", "breathing space"],
        "rules": [
            "Use a believable premium Shopee product scene instead of generic stock decor.",
            "Keep the product visually dominant and sharp at marketplace thumbnail size.",
            "Use clean contrast and negative space so the headline reads in one second.",
        ],
        "avoid": ["generic beige studio", "flat catalog lighting", "overdecorated props", "AI stock gloss"],
        "qc_focus": ["product shape", "brand/logo", "overlay text", "thumbnail readability"],
    },
    "problem-solution": {
        "intent": "show a clear problem-solution use case without making the scene unpleasant",
        "mood": "fresh resolution, lived-in Vietnamese home, clean but believable",
        "composition_priority": ["product hero", "readable headline", "problem cues", "fresh resolution"],
        "rules": [
            "Suggest the odor/problem with restrained context cues, not dirty or repulsive visuals.",
            "Use light, air, and spatial clarity to show the after-feeling.",
            "Keep props secondary; they must support the intent, not steal attention.",
        ],
        "avoid": ["gross dirt", "heavy smoke cloud", "chaotic bathroom", "too many problem props"],
        "qc_focus": ["claim net-impression", "problem cues", "product scale", "overlay text"],
    },
    "sensory-closeup": {
        "intent": "make ingredients/material cues feel tangible and premium",
        "mood": "natural, tactile, fresh, close enough to feel real",
        "composition_priority": ["product hero", "ingredient cue", "texture", "readable claim"],
        "rules": [
            "Use macro-like ingredient styling only where it supports the approved brief.",
            "Make natural materials tactile without turning the scene into a food/cosmetic ad if the product is not one.",
            "Keep lighting soft and dimensional, with controlled highlights on the product.",
        ],
        "avoid": ["messy ingredient spill", "fake liquid science visual", "oversaturated green", "3D render look"],
        "qc_focus": ["ingredient implication", "product label", "claim text", "color realism"],
    },
    "family-safe": {
        "intent": "communicate gentle home suitability without overstating safety",
        "mood": "warm, calm, protective, credible",
        "composition_priority": ["safe distance", "product hero", "family context", "soft readability"],
        "rules": [
            "Keep people/context in the background or side plane; product remains the commercial hero.",
            "Do not show spray/mist directed toward children, pregnant people, faces, food, or skin.",
            "Use a calm home scene that implies comfort rather than medical safety.",
        ],
        "avoid": ["child in spray path", "medical safety cues", "overly sentimental stock family", "uncanny faces"],
        "qc_focus": ["implied safety", "people realism", "product scale", "overlay text"],
    },
    "instructional": {
        "intent": "make usage steps instantly scannable",
        "mood": "clear, practical, clean, useful",
        "composition_priority": ["step order", "product hero", "gesture/action clarity", "text spacing"],
        "rules": [
            "Use a simple visual hierarchy: product/action first, steps second.",
            "Keep step cards aligned and spacious; do not let text crowd the product.",
            "Prefer fewer props and a clean background so instructions stay legible.",
        ],
        "avoid": ["tiny step text", "cropped instruction cards", "confusing arrows", "extra unapproved text"],
        "qc_focus": ["step text", "step order", "product action", "readability"],
    },
    "trust-proof": {
        "intent": "make proof/trust claims feel official and sober without fake documents",
        "mood": "transparent, clean, reliable, not bureaucratic",
        "composition_priority": ["proof bullets", "product hero", "brand cue", "calm whitespace"],
        "rules": [
            "Use restrained proof styling; avoid fake certificates, fake review snippets, or fake UI badges.",
            "Keep policy/proof bullets readable and aligned.",
            "Make the product feel official through composition and clarity, not through invented documents.",
        ],
        "avoid": ["fake certificate", "fake review", "seal overload", "policy day numbers", "tiny legal text"],
        "qc_focus": ["proof wording", "unapproved document imagery", "logo/domain", "overlay text"],
    },
    "combo-value": {
        "intent": "make bundle value and exact product count obvious",
        "mood": "clear, abundant, orderly, value-forward",
        "composition_priority": ["exact product count", "size hierarchy", "offer text", "cluster alignment"],
        "rules": [
            "Arrange bottles as a clean retail bundle, straight frontal, with each SKU count obvious.",
            "Use simple spacing and labels so the buyer sees what they receive immediately.",
            "Do not hide, crop, duplicate, or visually merge bottles.",
        ],
        "avoid": ["cropped bottle", "ambiguous gift size", "duplicated labels", "crowded bundle cluster"],
        "qc_focus": ["exact product count", "SKU size", "gift logic", "label consistency"],
    },
    "range-catalog": {
        "intent": "show variety clearly while keeping the range premium and organized",
        "mood": "organized, abundant, fresh, easy to choose",
        "composition_priority": ["exact SKU variety", "front-facing labels", "grid rhythm", "headline readability"],
        "rules": [
            "Use an orderly grid/row with consistent bottle scale and label orientation.",
            "Give each product enough space; variety must not become clutter.",
            "Keep background simple so scent/name differences remain the focus.",
        ],
        "avoid": ["invented scent names", "uneven bottle sizes", "crowded shelf", "tiny unreadable labels"],
        "qc_focus": ["SKU names", "bottle count", "label consistency", "grid readability"],
    },
}


def _norm_text(value):
    if value is None:
        return ""
    return str(value).casefold()


def _joined_block_text(block):
    return " ".join(
        _norm_text(block.get(key))
        for key in ("id", "prompt", "negative", "role", "title", "intent")
    )


def _has_word(text, word):
    return re.search(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])", text) is not None


def _text_zones(block):
    zones = block.get("text_zones")
    return zones if isinstance(zones, list) else None


def _text_zone_strings(block):
    strings = []
    for zone in _text_zones(block) or []:
        if isinstance(zone, dict) and zone.get("string"):
            strings.append(str(zone["string"]))
    return strings


def _append_negative(original, addition):
    original = str(original or "").strip()
    if not addition:
        return original
    if addition.casefold() in original.casefold():
        return original
    if not original:
        return addition
    return original.rstrip(".") + "; " + addition


def strip_resolver_suffix(prompt):
    prompt = str(prompt or "")
    marker_index = prompt.find(ART_DIRECTION_MARKER)
    if marker_index == -1:
        return prompt.strip()
    return prompt[:marker_index].rstrip()


def _is_handheld_block(block):
    text = _joined_block_text(block)
    return any(k in text for k in ("hand", "hold", "held", "holds", "holding", "cầm", "nắm"))


def _is_product_only_block(block):
    return _text_zones(block) == [] or str(block.get("section", "")).casefold() == "phanloai"


def infer_archetype(block):
    text = _joined_block_text(block)
    source_count = len(block.get("source_images") or [])
    if any(k in text for k in ("combo", "tặng", "càng mua", "2×", "2x", "bundle")):
        return "combo-value"
    if (
        source_count >= 5
        or any(k in text for k in ("mùi hương", "scent range", "scent lineup", "chọn theo gu", "product range"))
        or _has_word(text, "range")
        or _has_word(text, "catalog")
    ):
        return "range-catalog"
    if any(k in text for k in ("lắc", "mở khoá", "mở khóa", "xịt cách", "đóng khoá", "đóng khóa", "step", "1.", "2.")):
        return "instructional"
    if any(k in text for k in ("chính hãng", "minh bạch", "hoá đơn", "hóa đơn", "xuất xứ", "đổi trả", "hoàn tiền", "proof")):
        return "trust-proof"
    if any(k in text for k in ("trẻ nhỏ", "mẹ bầu", "dịu nhẹ", "family", "baby", "pregnant")):
        return "family-safe"
    if any(k in text for k in ("mùi hôi", "ẩm mốc", "thức ăn", "nhà vệ sinh", "toilet", "odor", "bathroom")):
        return "problem-solution"
    if any(k in text for k in ("thành phần", "thiên nhiên", "tinh dầu thật", "không hương liệu", "ingredient", "natural")):
        return "sensory-closeup"
    return "premium-clean"


def infer_risk_level(block, archetype):
    source_count = len(block.get("source_images") or [])
    if source_count >= 3 or archetype in {"combo-value", "range-catalog"}:
        return "HIGH_NATIVE_FRONT_SWAP_REVIEW"
    if archetype in {"family-safe", "trust-proof", "instructional", "problem-solution"}:
        return "MEDIUM_NATIVE_QC"
    if source_count:
        return "MEDIUM_NATIVE_QC"
    return "LOW_DECORATIVE_NATIVE"


def build_art_direction(block):
    archetype = infer_archetype(block)
    base = ARCHETYPES[archetype]
    return {
        "archetype": archetype,
        "intent": base["intent"],
        "mood": base["mood"],
        "risk_level": infer_risk_level(block, archetype),
        "allow_composition_deviation": True,
        "must_preserve": [
            "approved marketing intent",
            "exact quoted overlay text",
            "source_images/SKU identity",
            "negative compliance constraints",
        ],
        "composition_priority": list(base["composition_priority"]),
        "aesthetic_rules": list(base["rules"]),
        "avoid": list(base["avoid"]),
        "qc_focus": list(base["qc_focus"]),
    }


def art_direction_prompt(ad):
    lines = [
        "ART DIRECTION (aesthetic execution; preserve the approved marketing intent):",
        "- Interpret the existing prompt and quoted strings as the locked brief; do not change meaning, claims, SKU, or text.",
        f"- Visual archetype: {ad['archetype']}. Intent: {ad['intent']}. Mood: {ad['mood']}.",
        "- Composition priority: " + " > ".join(ad["composition_priority"]) + ".",
    ]
    for rule in ad["aesthetic_rules"]:
        lines.append("- " + rule)
    learned_effects = ad.get("learned_effects") or {}
    if learned_effects:
        effects = []
        for effect_name in sorted(learned_effects):
            descriptor = learned_effects[effect_name]
            effects.append(
                "%s=%s (ratio %s)"
                % (effect_name, descriptor.get("value"), descriptor.get("ratio"))
            )
        lines.append("- Learned policy effects: " + "; ".join(effects) + ".")
    lines.append("- Avoid: " + "; ".join(ad["avoid"]) + ".")
    lines.append(
        "- Native edit accepted: keep product faithful and commercially believable; label may be re-rendered but must not invent or alter major brand/SKU/claim wording."
    )
    lines.append("- QC focus after render: " + "; ".join(ad["qc_focus"]) + ".")
    return " ".join(lines)


def execution_contract_prompt(block):
    lines = []
    zones = _text_zones(block)
    if _is_product_only_block(block):
        reasons = []
        if str(block.get("section", "")).casefold() == "phanloai":
            reasons.append("section=phanloai")
        if zones == []:
            reasons.append("text_zones=[]")
        reason = " and ".join(reasons)
        lines.extend(
            [
                "PRODUCT-ONLY BLOCK: %s is a hard contract." % reason,
                "Produce a clean product-only variation image using the attached source product as the only commercial subject.",
                "Add no external commercial overlay: no added overlay text, no icons, no logo, no domain, no badges, no headline, no CTA, no claim banners outside the physical product label.",
                "For section=phanloai, ignore earlier overlay/text_zones or offer wording in the source pack; those are listing UI labels, not image overlay.",
                "For combo/size variants, show bundle value only through the physical product count, relative bottle size, and source labels.",
                "The only readable words allowed are words already printed on the source product label.",
                "Use exactly one source product for each source image; do not duplicate bottles, add extra SKUs, or invent variant labels.",
            ]
        )
    elif zones:
        quoted = ", ".join('"%s"' % s for s in _text_zone_strings(block))
        lines.extend(
            [
                "AUTHORIZED OVERLAY TEXT ONLY: render exactly the text_zones strings and no other external overlay text.",
                "Allowed overlay strings: %s." % quoted,
                "omit optional pills, badges, icons, captions, CTAs, logos, or claims not listed above, even if the earlier prompt mentions them as optional.",
            ]
        )

    if _is_handheld_block(block):
        lines.extend(
            [
                "HANDHELD PRODUCT CONTRACT: show exactly one bottle from the attached source image.",
                "The hand may touch only the side/lower edge; keep the front label fully visible, frontal, and unobstructed.",
                "no duplicate bottle, no second background bottle, and do not rotate the product away from the camera.",
            ]
        )

    if not lines:
        return ""
    return "EXECUTION CONTRACT (hard render constraints): " + " ".join("- " + line for line in lines)


def execution_negative_contract(block):
    additions = []
    zones = _text_zones(block)
    if _is_product_only_block(block):
        additions.append("no added overlay text, no icons, no logo, no domain, no badges, no headline, no CTA outside the product label")
    elif zones:
        additions.append("no extra overlay text beyond text_zones, no optional pills, no unlisted badges, no unlisted claims")
    if _is_handheld_block(block):
        additions.append("no duplicate bottle, no obscured front label, no turned-away product")
    return "; ".join(additions)


def _policy_context(block, art_direction):
    zones = _text_zones(block)
    if zones == []:
        text_zone_state = "empty"
    elif zones:
        text_zone_state = "present"
    else:
        text_zone_state = "absent"
    source_count = len(block.get("source_images") or [])
    if source_count == 0:
        source_count_bucket = "none"
    elif source_count == 1:
        source_count_bucket = "single"
    elif source_count <= 4:
        source_count_bucket = "few"
    else:
        source_count_bucket = "many"
    return {
        "section": block.get("section"),
        "role": block.get("role"),
        "aspect": block.get("aspect"),
        "output": block.get("output"),
        "archetype": art_direction.get("archetype"),
        "risk_level": art_direction.get("risk_level"),
        "text_zone_state": text_zone_state,
        "source_count_bucket": source_count_bucket,
        "is_product_only": _is_product_only_block(block),
        "is_handheld": _is_handheld_block(block),
    }


def _selected_policy_rules(policy, art_direction, block):
    if policy is None:
        return []
    return select_active_rules(policy, _policy_context(block, art_direction))


def _compile_policy_rules(rules):
    if not rules:
        return {}, []
    learned_effects, conflicts = compile_effects(rules)
    if conflicts:
        names = ", ".join(
            "%s (%s)" % (conflict["effect"], ", ".join(conflict["rule_ids"]))
            for conflict in conflicts
        )
        raise ValueError("policy rule conflicts: " + names)
    return learned_effects, rules


def _rule_ids(rules):
    return sorted(str(rule.get("rule_id")) for rule in rules if rule.get("rule_id"))


def _technique_ids(rules):
    ids = []
    for rule in rules:
        for technique_id in rule.get("technique_ids") or []:
            ids.append(str(technique_id))
    return sorted(set(ids))


def _execution_negative_prompt(source_negative, execution_negative):
    lines = []
    source_negative = str(source_negative or "").strip()
    execution_negative = str(execution_negative or "").strip()
    if source_negative:
        lines.append("SOURCE NEGATIVE (locked; do not rewrite source field): " + source_negative)
    if execution_negative:
        lines.append("EXECUTION NEGATIVE (hard render constraints): " + execution_negative)
    return " ".join(lines)


def resolve_block(block, policy=None, policy_hash=None):
    resolved = copy.deepcopy(block)
    original_prompt = strip_resolver_suffix(resolved.get("prompt"))
    resolved["prompt"] = original_prompt
    ad = build_art_direction(resolved)
    selected_rules = _selected_policy_rules(policy, ad, resolved)
    learned_effects, applied_rules = _compile_policy_rules(selected_rules)
    execution_negative = execution_negative_contract(resolved)
    ad["execution_negative"] = execution_negative
    if learned_effects:
        ad["learned_effects"] = learned_effects
    resolved["art_direction"] = ad
    prompt_parts = [original_prompt, art_direction_prompt(ad)]
    contract = execution_contract_prompt(resolved)
    if contract:
        prompt_parts.append(contract)
    negative_prompt = _execution_negative_prompt(resolved.get("negative"), execution_negative)
    if negative_prompt:
        prompt_parts.append(negative_prompt)
    resolved["prompt"] = "\n\n".join(part for part in prompt_parts if part).strip()
    resolved["art_direction"]["policy_rule_ids"] = _rule_ids(applied_rules)
    resolved["art_direction"]["policy_technique_ids"] = _technique_ids(applied_rules)
    return resolved


def resolve_pack(pack, policy=None):
    resolved = copy.deepcopy(pack)
    blocks = resolved.get("blocks")
    if not isinstance(blocks, list):
        raise ValueError("pack must be an object with a blocks list")
    policy_hash = canonical_hash(policy) if policy else None
    resolved["blocks"] = [resolve_block(block, policy, policy_hash) for block in blocks]
    applied_rule_ids = []
    applied_technique_ids = []
    for block in resolved["blocks"]:
        ad = block.get("art_direction") or {}
        applied_rule_ids.extend(ad.pop("policy_rule_ids", []))
        applied_technique_ids.extend(ad.pop("policy_technique_ids", []))
    meta = dict(resolved.get("art_direction_meta") or {})
    meta.update(
        {
            "resolver": "tools/resolve_art_direction.py",
            "mode": "append-only aesthetic execution",
            "contract": "marketing/content/source fields preserved; art_direction appended",
            "policy_version": (policy.get("version") or policy.get("schema_version")) if policy else None,
            "policy_hash": policy_hash,
            "rule_ids": sorted(set(applied_rule_ids)),
            "technique_ids": sorted(set(applied_technique_ids)),
        }
    )
    resolved["art_direction_meta"] = meta
    return resolved


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--policy")
    args = ap.parse_args(argv)

    pack_path = Path(args.pack)
    out_path = Path(args.out)
    try:
        policy = load_policy(args.policy) if args.policy else None
        data = json.loads(pack_path.read_text(encoding="utf-8"))
        resolved = resolve_pack(data, policy)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(resolved, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    blocks = len(resolved.get("blocks") or [])
    print("resolve_art_direction: wrote %s (%d blocks)" % (out_path, blocks))
    return 0


if __name__ == "__main__":
    sys.exit(main())
