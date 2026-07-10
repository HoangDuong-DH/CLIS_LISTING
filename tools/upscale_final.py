# -*- coding: utf-8 -*-
# upscale_final.py — nâng ảnh render out/ lên đúng 'output' spec mỗi block (LANCZOS) -> final/
# Dùng: python tools/upscale_final.py [listing_id]   (mặc định 47001955216)
# Đọc pack snapshot để lấy output size từng block (vd 2000x2000 / 1536x2048).
import argparse, json, os, sys
from pathlib import Path
from PIL import Image

def repo_root():
    return Path(__file__).resolve().parents[1]

def parse_size(s):
    w, h = s.lower().replace(" ", "").split("x")
    return (int(w), int(h))


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def json_content_hash(path):
    data = load_json(path)
    canonical = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    import hashlib
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def resolve_current_pack(listing_dir):
    pack_dir = Path(listing_dir) / "pack"
    base = pack_dir / "pack_render.json"
    art = pack_dir / "pack_render_art.json"
    legacy = pack_dir / "pack.json"
    if art.is_file() and (not base.is_file() or art.stat().st_mtime >= base.stat().st_mtime):
        return art.resolve()
    if base.is_file():
        return base.resolve()
    return legacy.resolve()


def target_size_for_block(block):
    if str(block.get("section", "")).casefold() == "phanloai":
        return (800, 800)
    return parse_size(block.get("output", "2000x2000"))


def classification_target(block, actual_size):
    if str(block.get("section", "")).casefold() != "phanloai":
        return target_size_for_block(block)
    width, height = actual_size
    if width != height:
        raise ValueError("classification render must be square before 800x800 export: %sx%s" % (width, height))
    return (800, 800)


def _inside(child, parent):
    try:
        Path(child).resolve().relative_to(Path(parent).resolve())
        return True
    except ValueError:
        return False


def _path_allowed(path, allowed_roots):
    return any(_inside(path, root) for root in allowed_roots)


def _resolve_manifest_pack_path(raw_pack_path, listing_dir, allowed_roots, field):
    raw = Path(raw_pack_path)
    candidates = []
    if raw.is_absolute():
        candidates.append(raw)
    else:
        candidates.append(Path(listing_dir) / raw)
        candidates.append(Path.cwd() / raw)
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved.exists():
            if not _path_allowed(resolved, allowed_roots):
                raise ValueError("manifest pack_path escapes listing_dir for %s: %s" % (field, resolved))
            return resolved
    resolved = candidates[0].resolve()
    if not _path_allowed(resolved, allowed_roots):
        raise ValueError("manifest pack_path escapes listing_dir for %s: %s" % (field, resolved))
    if not resolved.is_file():
        raise ValueError("manifest pack_path missing for %s: %s" % (field, resolved))
    return resolved


def _pack_hash_for_decl(decl):
    try:
        return json_content_hash(decl["path"])
    except Exception as e:
        raise ValueError("manifest pack content error for %s %s: %s" % (decl["field"], decl["path"], e))


def _validate_tier_content(decls):
    first = None
    for decl in decls:
        decl["content_hash"] = _pack_hash_for_decl(decl)
        if first is None:
            first = decl
        elif decl["content_hash"] != first["content_hash"]:
            raise ValueError(
                "manifest pack content disagreement: %s %s vs %s %s"
                % (first["field"], first["path"], decl["field"], decl["path"])
            )


def _collect_manifest_pack_declarations(manifest, listing_dir, allowed_roots):
    decls = []
    run = manifest.get("run") if isinstance(manifest.get("run"), dict) else {}
    for field in ("pack_snapshot_path", "pack_snapshot"):
        if run.get(field):
            decls.append(
                {
                    "tier": 0,
                    "field": "run.%s" % field,
                    "path": _resolve_manifest_pack_path(run[field], listing_dir, allowed_roots, "run.%s" % field),
                }
            )
    if run.get("pack_path"):
        decls.append(
            {
                "tier": 1,
                "field": "run.pack_path",
                "path": _resolve_manifest_pack_path(run["pack_path"], listing_dir, allowed_roots, "run.pack_path"),
            }
        )
    tasks = manifest.get("tasks", {})
    records = tasks.values() if isinstance(tasks, dict) else tasks
    if isinstance(tasks, dict):
        iterable = tasks.items()
    else:
        iterable = [(str(index), rec) for index, rec in enumerate(records)]
    for key, rec in iterable:
        if not isinstance(rec, dict) or not rec.get("pack_path"):
            continue
        field = "tasks.%s.pack_path" % key
        decls.append(
            {
                "tier": 2,
                "field": field,
                "path": _resolve_manifest_pack_path(rec["pack_path"], listing_dir, allowed_roots, field),
            }
        )
    for tier in (0, 1, 2):
        _validate_tier_content([decl for decl in decls if decl["tier"] == tier])
    return decls


def _select_manifest_pack_declaration(decls):
    if not decls:
        return None
    selected = sorted(decls, key=lambda decl: decl["tier"])[0]
    selected_hash = selected.get("content_hash") or _pack_hash_for_decl(selected)
    for decl in decls:
        decl_hash = decl.get("content_hash") or _pack_hash_for_decl(decl)
        if decl_hash != selected_hash:
            raise ValueError(
                "manifest pack content disagreement: selected %s %s vs %s %s"
                % (selected["field"], selected["path"], decl["field"], decl["path"])
            )
    return selected


def resolve_export_pack(listing_dir, manifest_path=None):
    listing_dir = Path(listing_dir).resolve()
    selected_manifest = Path(manifest_path).resolve() if manifest_path else listing_dir / "render_manifest.json"
    if manifest_path and not _inside(selected_manifest, listing_dir):
        raise ValueError("manifest path escapes listing_dir: %s" % selected_manifest)
    allowed_roots = [listing_dir]
    if manifest_path or selected_manifest.exists():
        if not selected_manifest.is_file():
            raise FileNotFoundError("manifest not found: %s" % selected_manifest)
        manifest = load_json(selected_manifest)
        selected = _select_manifest_pack_declaration(
            _collect_manifest_pack_declarations(manifest, listing_dir, allowed_roots)
        )
        if not selected:
            raise ValueError("manifest has no task pack_path records: %s" % selected_manifest)
        return load_json(selected["path"]), selected["path"]

    fallback = resolve_current_pack(listing_dir)
    return load_json(fallback), fallback


def atomic_save_png(image, dest):
    dest = Path(dest)
    tmp = dest.with_name(dest.name + ".tmp")
    image.save(tmp, "PNG")
    os.replace(tmp, dest)


def atomic_save_jpg(image, dest, quality):
    dest = Path(dest)
    tmp = dest.with_name(dest.name + ".tmp")
    image.save(tmp, "JPEG", quality=quality, optimize=True, progressive=True)
    os.replace(tmp, dest)


def export_jpg_under_limit(src, dest, quality=85, max_bytes=2 * 1024 * 1024):
    src = Path(src)
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        rgb = im.convert("RGB")
        q = int(quality)
        while q >= 70:
            atomic_save_jpg(rgb, dest, q)
            size = dest.stat().st_size
            if size <= max_bytes:
                return size
            q -= 5
    return dest.stat().st_size


def _export_plan(listing_dir, pack):
    listing_dir = Path(listing_dir)
    outdir = listing_dir / "out"
    blockmap = {str(b["id"]): b for b in pack["blocks"]}
    plan = []
    if not outdir.is_dir():
        return plan
    for f in sorted(os.listdir(outdir)):
        if not f.endswith(".png"):
            continue
        parts = f[:-4].split("_")            # {listing}_{block}_d{n}
        if len(parts) < 3 or parts[1] not in blockmap:
            continue
        src = outdir / f
        with Image.open(src) as im:
            actual_size = im.size
        block = blockmap[parts[1]]
        target = classification_target(block, actual_size)
        plan.append((src, f, target))
    return plan


def export_listing(listing_dir, manifest_path=None):
    listing_dir = Path(listing_dir).resolve()
    pack, _ = resolve_export_pack(listing_dir, manifest_path)
    plan = _export_plan(listing_dir, pack)
    finaldir = listing_dir / "final"
    jpgdir = listing_dir / "final_jpg"
    os.makedirs(finaldir, exist_ok=True)
    os.makedirs(jpgdir, exist_ok=True)
    n = 0
    for src, f, tgt in plan:
        im = Image.open(src).convert("RGB")
        up = im.resize(tgt, Image.LANCZOS)
        final_png = finaldir / f
        atomic_save_png(up, final_png)
        jpg_name = Path(f).with_suffix(".jpg").name
        jpg_size = export_jpg_under_limit(final_png, jpgdir / jpg_name)
        print("%-30s %s -> %s  jpg=%dB" % (f, im.size, tgt, jpg_size))
        n += 1
    print("upscaled %d -> final/ and final_jpg/  (LANCZOS interpolation; JPG q85 target <2MB)" % n)
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("listing_id", nargs="?", default="47001955216")
    ap.add_argument("--listing-dir", default=None)
    ap.add_argument("--manifest", default=None)
    args = ap.parse_args()
    root = repo_root()
    listing_dir = Path(args.listing_dir) if args.listing_dir else root / "listings" / args.listing_id
    export_listing(listing_dir, args.manifest)

if __name__ == "__main__":
    main()
