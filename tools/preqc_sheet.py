# -*- coding: utf-8 -*-
# preqc_sheet.py - sinh CONTACT-SHEET PRE-QC: moi anh RENDER dat CANH anh RAW nguon
# cua no (side-by-side), de reviewer so tung cap. Dung:
# python tools/preqc_sheet.py [listing_id] -> listings/{id}/preqc/{id}_{block}_sheet.png
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path, PureWindowsPath

from PIL import Image, ImageDraw

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

PANEL_H = 760
GAP = 12
LABEL_H = 26
REPORT_SCHEMA_VERSION = "1.0.0"


def repo_root():
    return Path(__file__).resolve().parents[1]


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def listing_id_from_dir(listing_dir):
    return Path(listing_dir).name


def _safe_relative_path(text):
    raw = str(text)
    win_path = PureWindowsPath(raw)
    if win_path.drive or win_path.root:
        raise RuntimeError("unsafe relative path: %s" % text)
    if any(part == ".." for part in win_path.parts):
        raise RuntimeError("unsafe relative path: %s" % text)

    path = Path(raw.replace("\\", "/"))
    if path.is_absolute():
        raise RuntimeError("unsafe relative path: %s" % text)
    if any(part == ".." for part in path.parts):
        raise RuntimeError("unsafe relative path: %s" % text)
    return path


def resolve_declared_path(path_text, listing_dir):
    path = _safe_relative_path(path_text)
    if path.is_absolute():
        return path.resolve()

    listing_dir = Path(listing_dir).resolve()
    parts = path.parts
    listing_id = listing_id_from_dir(listing_dir)
    for i in range(len(parts) - 1):
        if parts[i].lower() == "listings" and parts[i + 1] == listing_id:
            return (listing_dir / Path(*parts[i + 2 :])).resolve()

    candidates = [
        (Path.cwd() / path).resolve(),
        (repo_root() / path).resolve(),
        (listing_dir / path).resolve(),
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[0]


def default_pack_path(listing_dir):
    listing_dir = Path(listing_dir)
    for name in ("pack_render.json", "pack.json"):
        path = listing_dir / "pack" / name
        if path.is_file():
            return path
    return listing_dir / "pack" / "pack_render.json"


def default_manifest_path(listing_dir):
    path = Path(listing_dir) / "render_manifest.json"
    return path if path.is_file() else None


def _manifest_pack_paths(manifest):
    paths = []
    run = manifest.get("run") or {}
    for key in ("pack_path", "pack_snapshot", "pack_snapshot_path"):
        if run.get(key):
            paths.append(run[key])
    for task in (manifest.get("tasks") or {}).values():
        if task.get("pack_path"):
            paths.append(task["pack_path"])
    return paths


def _manifest_tasks(manifest):
    tasks = manifest.get("tasks")
    if not isinstance(tasks, dict):
        raise RuntimeError("manifest tasks missing or not an object")
    if not tasks:
        raise RuntimeError("manifest tasks empty")
    for task_id, task in tasks.items():
        if not isinstance(task, dict):
            raise RuntimeError("manifest task is not an object: %s" % task_id)
    return tasks


def _ensure_agree(paths, listing_dir):
    resolved = [resolve_declared_path(path, listing_dir) for path in paths]
    unique = {str(path).lower() for path in resolved}
    if len(unique) > 1:
        raise RuntimeError("manifest task pack paths disagree")
    return resolved[0] if resolved else None


def resolve_preqc_inputs(
    listing_dir: Path, manifest_path: Path | None = None, state: dict | None = None
) -> tuple[dict, Path, dict]:
    listing_dir = Path(listing_dir).resolve()
    if state is not None:
        state["listing_id"] = listing_id_from_dir(listing_dir)

    manifest = {}
    resolved_manifest_path = None
    if manifest_path:
        resolved_manifest_path = Path(manifest_path).resolve()
        if state is not None:
            state["manifest_path"] = str(resolved_manifest_path)
        manifest = load_json(resolved_manifest_path)
        tasks = _manifest_tasks(manifest)
        if state is not None:
            state["tasks"] = tasks
            state["manifest"] = manifest

    pack_path = _ensure_agree(_manifest_pack_paths(manifest), listing_dir)
    if manifest_path and pack_path is None:
        raise RuntimeError("manifest pack_path missing")
    if pack_path is None:
        pack_path = default_pack_path(listing_dir).resolve()
    if state is not None:
        state["pack_path"] = str(pack_path)
    if not pack_path.is_file():
        raise RuntimeError("missing pack: %s" % pack_path)

    pack = load_json(pack_path)
    if state is not None:
        state["pack"] = pack
    if resolved_manifest_path:
        manifest["_manifest_path"] = str(resolved_manifest_path)
    manifest["_pack_path"] = str(pack_path)
    return pack, pack_path, manifest


def panel(im, label):
    w = max(1, int(im.width * PANEL_H / im.height))
    im2 = im.convert("RGB").resize((w, PANEL_H), Image.LANCZOS)
    canvas = Image.new("RGB", (w, PANEL_H + LABEL_H), (245, 245, 245))
    canvas.paste(im2, (0, LABEL_H))
    d = ImageDraw.Draw(canvas)
    d.text((4, 6), label[:60], fill=(20, 20, 20))
    return canvas


def _block_by_id(pack):
    return {str(block.get("id")): block for block in pack.get("blocks", [])}


def _block_id_from_task(task_id, listing_id):
    prefix = "%s_" % listing_id
    stem = str(task_id)
    if stem.startswith(prefix):
        stem = stem[len(prefix) :]
    return stem.split("_")[0]


def _legacy_render_path(listing_dir, listing_id, block_id):
    for base in (listing_dir / "final", listing_dir / "out"):
        if not base.is_dir():
            continue
        for path in sorted(base.iterdir()):
            if path.name.startswith("%s_%s_d" % (listing_id, block_id)) and path.suffix.lower() == ".png":
                return path
    return None


def _render_path_for_task(listing_dir, listing_id, block_id, task):
    if task and task.get("output_path"):
        declared = resolve_declared_path(task["output_path"], listing_dir)
        final_candidate = listing_dir / "final" / declared.name
        if final_candidate.is_file():
            return final_candidate
        return declared
    return _legacy_render_path(listing_dir, listing_id, block_id)


def _expected_items(listing_dir, pack, tasks):
    listing_id = str(pack.get("listing") or listing_id_from_dir(listing_dir))
    blocks = _block_by_id(pack)
    if tasks:
        items = []
        for task_id, task in sorted(tasks.items()):
            expected_id = str(task.get("task_id") or task_id)
            block_id = _block_id_from_task(expected_id, listing_id)
            block = blocks.get(block_id)
            if block is None:
                raise RuntimeError("missing pack block for task: %s" % expected_id)
            items.append((expected_id, block_id, block, task))
        return listing_id, items
    return listing_id, [
        ("%s_%s_d1" % (listing_id, str(block.get("id"))), str(block.get("id")), block, None)
        for block in pack.get("blocks", [])
    ]


def _source_paths(listing_dir, block):
    paths = []
    raw_dir = Path(listing_dir) / "raw"
    for source in block.get("source_images") or []:
        name = source.get("file", "")
        if name:
            paths.append(raw_dir / name)
    return paths


def _find_missing(listing_dir, pack, tasks):
    listing_dir = Path(listing_dir).resolve()
    listing_id, items = _expected_items(listing_dir, pack, tasks)
    missing_renders = []
    missing_sources = []
    resolved = []
    for task_id, block_id, block, task in items:
        render_path = _render_path_for_task(listing_dir, listing_id, block_id, task)
        if render_path is None or not render_path.is_file():
            missing_renders.append(str(render_path or "%s_%s_d*.png" % (listing_id, block_id)))
        source_paths = _source_paths(listing_dir, block)
        for source_path in source_paths:
            if not source_path.is_file():
                missing_sources.append(str(source_path))
        resolved.append((task_id, block_id, block, render_path, source_paths))
    return listing_id, resolved, missing_renders, missing_sources


def _validate_expected(listing_dir, pack, tasks):
    listing_id, resolved, missing_renders, missing_sources = _find_missing(listing_dir, pack, tasks)
    if missing_renders:
        raise RuntimeError("missing render: %s" % ", ".join(missing_renders))
    if missing_sources:
        raise RuntimeError("missing raw source: %s" % ", ".join(missing_sources))
    return listing_id, resolved


def build_sheets(listing_dir: Path, pack: dict, tasks: dict) -> dict:
    listing_dir = Path(listing_dir).resolve()
    listing_id, items = _validate_expected(listing_dir, pack, tasks)
    preqc = listing_dir / "preqc"
    preqc.mkdir(parents=True, exist_ok=True)
    sheet_paths = []
    for _task_id, block_id, _block, render_path, source_paths in items:
        panels = [panel(Image.open(render_path), "RENDER %s" % block_id)]
        for source_path in source_paths:
            panels.append(panel(Image.open(source_path), "RAW %s" % source_path.name))
        width = sum(p.width for p in panels) + GAP * (len(panels) + 1)
        sheet = Image.new("RGB", (width, PANEL_H + LABEL_H + GAP * 2), (255, 255, 255))
        x = GAP
        for item in panels:
            sheet.paste(item, (x, GAP))
            x += item.width + GAP
        outp = preqc / ("%s_%s_sheet.png" % (listing_id, block_id))
        sheet.save(outp)
        print("PRE-QC sheet: %s  (render + %d raw)" % (outp.name, len(panels) - 1))
        sheet_paths.append(str(outp))
    print("\n%d contact-sheet -> preqc/  (mo tung sheet so RENDER vs RAW side-by-side)" % len(sheet_paths))
    return {"sheet_paths": sheet_paths}


def make_report(
    listing_dir,
    pack_path,
    manifest_path,
    pack,
    tasks,
    sheet_paths,
    status,
    missing_renders=None,
    missing_sources=None,
):
    listing_id, items = _expected_items(Path(listing_dir).resolve(), pack, tasks)
    return {
        "schema_version": REPORT_SCHEMA_VERSION,
        "listing_id": listing_id,
        "pack_path": str(Path(pack_path).resolve()) if pack_path else None,
        "manifest_path": str(Path(manifest_path).resolve()) if manifest_path else None,
        "expected_blocks": [task_id for task_id, _block_id, _block, _task in items],
        "sheet_paths": sheet_paths,
        "missing_renders": missing_renders or [],
        "missing_sources": missing_sources or [],
        "status": status,
    }


def safe_expected_blocks(pack, tasks):
    if isinstance(tasks, dict) and tasks:
        return [str((task.get("task_id") if isinstance(task, dict) else None) or task_id) for task_id, task in sorted(tasks.items())]
    if isinstance(pack, dict):
        listing_id = str(pack.get("listing") or "")
        return [
            "%s_%s_d1" % (listing_id, str(block.get("id")))
            for block in pack.get("blocks", [])
            if isinstance(block, dict)
        ]
    return []


def hold_report(listing_dir, manifest_path, state, error, missing_renders=None, missing_sources=None):
    state = state or {}
    pack = state.get("pack")
    tasks = state.get("tasks")
    return {
        "schema_version": REPORT_SCHEMA_VERSION,
        "listing_id": state.get("listing_id") or listing_id_from_dir(listing_dir),
        "pack_path": state.get("pack_path"),
        "manifest_path": state.get("manifest_path") or (str(Path(manifest_path).resolve()) if manifest_path else None),
        "expected_blocks": safe_expected_blocks(pack, tasks),
        "sheet_paths": [],
        "missing_renders": missing_renders or [],
        "missing_sources": missing_sources or [],
        "status": "HOLD",
        "error": str(error),
    }


def atomic_write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)


def parse_args(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("listing_id", nargs="?", default=None)
    parser.add_argument("--listing-dir", dest="listing_dir")
    parser.add_argument("--manifest", dest="manifest")
    parser.add_argument("--report", dest="report")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    listing = args.listing_id or "47001955216"
    listing_dir = Path(args.listing_dir).resolve() if args.listing_dir else repo_root() / "listings" / listing
    manifest_path = Path(args.manifest).resolve() if args.manifest else None
    pack = None
    pack_path = None
    manifest = {}
    state = {
        "listing_id": listing_id_from_dir(listing_dir),
        "manifest_path": str(manifest_path) if manifest_path else None,
    }
    try:
        pack, pack_path, manifest = resolve_preqc_inputs(listing_dir, manifest_path, state)
        tasks = manifest.get("tasks") or {}
        result = build_sheets(listing_dir, pack, tasks)
        if args.report:
            atomic_write_json(
                args.report,
                make_report(listing_dir, pack_path, manifest_path, pack, tasks, result["sheet_paths"], "READY"),
            )
        return 0
    except Exception as exc:
        if args.report:
            missing_renders = []
            missing_sources = []
            if pack is not None:
                try:
                    _listing_id, _items, missing_renders, missing_sources = _find_missing(
                        listing_dir, pack, manifest.get("tasks") or {}
                    )
                except Exception:
                    missing_renders = []
                    missing_sources = []
            atomic_write_json(args.report, hold_report(listing_dir, manifest_path, state, exc, missing_renders, missing_sources))
        print("PRE-QC HOLD: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
