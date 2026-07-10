import unittest
import importlib.util
import json
import os
import tempfile
from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]


def load_tool(rel):
    path = ROOT / rel
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_pack(path, label):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"listing": "L1", "blocks": [{"id": label, "output": "1000x1000"}]}
    path.write_text(json.dumps(data), encoding="utf-8")
    return data


class PortableToolsTests(unittest.TestCase):
    def test_postprocess_tools_do_not_hardcode_repo_root(self):
        for rel in ("tools/preqc_sheet.py", "tools/upscale_final.py"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn(r"D:\LISTING AUDIT_FIX\CLIS_LISTING", text)
            self.assertIn("repo_root", text)

    def test_upscale_writes_final_png_atomically(self):
        mod = load_tool("tools/upscale_final.py")
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "final.png"
            Image.new("RGB", (1, 1), "red").save(dest)

            mod.atomic_save_png(Image.new("RGB", (2, 2), "green"), dest)

            with Image.open(dest) as im:
                self.assertEqual(im.size, (2, 2))
            self.assertEqual(list(Path(td).glob("*.tmp")), [])

    def test_phanloai_blocks_export_800_square_even_if_pack_output_is_large(self):
        mod = load_tool("tools/upscale_final.py")

        block = {"id": "13", "section": "phanloai", "output": "2000x2000"}

        self.assertEqual(mod.target_size_for_block(block), (800, 800))

    def test_non_square_classification_is_hold_not_resize(self):
        mod = load_tool("tools/upscale_final.py")

        with self.assertRaisesRegex(ValueError, "classification render must be square"):
            mod.classification_target({"section": "phanloai"}, (1024, 1536))

    def test_valid_square_classification_exports_800_square(self):
        mod = load_tool("tools/upscale_final.py")

        self.assertEqual(mod.classification_target({"section": "phanloai"}, (1024, 1024)), (800, 800))

    def test_export_uses_manifest_pack_snapshot(self):
        mod = load_tool("tools/upscale_final.py")
        with tempfile.TemporaryDirectory() as td:
            listing_dir = Path(td) / "listing"
            pack_dir = listing_dir / "pack"
            pack_dir.mkdir(parents=True)
            legacy_pack = pack_dir / "pack.json"
            run_pack = listing_dir / "render_runs" / "r1" / "pack_render_art.json"
            run_pack.parent.mkdir(parents=True)
            legacy_pack.write_text(json.dumps({"blocks": []}), encoding="utf-8")
            run_pack.write_text(json.dumps({"blocks": []}), encoding="utf-8")
            manifest_path = listing_dir / "render_manifest.json"
            manifest_path.write_text(
                json.dumps({"tasks": {"L1_01_d1": {"pack_path": str(run_pack)}}}),
                encoding="utf-8",
            )

            pack, path = mod.resolve_export_pack(listing_dir, manifest_path)

            self.assertEqual(run_pack.resolve(), path.resolve())
            self.assertEqual({"blocks": []}, pack)

    def test_default_manifest_wins_over_legacy_pack(self):
        mod = load_tool("tools/upscale_final.py")
        with tempfile.TemporaryDirectory() as td:
            listing_dir = Path(td) / "listing"
            pack_dir = listing_dir / "pack"
            pack_dir.mkdir(parents=True)
            legacy_pack = pack_dir / "pack.json"
            run_pack = listing_dir / "render_runs" / "r1" / "pack_render_art.json"
            run_pack.parent.mkdir(parents=True)
            legacy_pack.write_text(json.dumps({"blocks": [{"id": "old"}]}), encoding="utf-8")
            run_pack.write_text(json.dumps({"blocks": [{"id": "new"}]}), encoding="utf-8")
            (listing_dir / "render_manifest.json").write_text(
                json.dumps({"tasks": {"L1_01_d1": {"pack_path": str(run_pack)}}}),
                encoding="utf-8",
            )

            pack, path = mod.resolve_export_pack(listing_dir)

            self.assertEqual(run_pack.resolve(), path.resolve())
            self.assertEqual([{"id": "new"}], pack["blocks"])

    def test_no_manifest_prefers_fresh_art_pack_over_render_pack(self):
        mod = load_tool("tools/upscale_final.py")
        with tempfile.TemporaryDirectory() as td:
            listing_dir = Path(td) / "listing"
            base = listing_dir / "pack" / "pack_render.json"
            art = listing_dir / "pack" / "pack_render_art.json"
            write_pack(base, "base")
            write_pack(art, "art")
            os.utime(base, (100, 100))
            os.utime(art, (200, 200))

            pack, path = mod.resolve_export_pack(listing_dir)

            self.assertEqual(art.resolve(), path.resolve())
            self.assertEqual("art", pack["blocks"][0]["id"])

    def test_no_manifest_uses_render_pack_when_art_pack_is_stale(self):
        mod = load_tool("tools/upscale_final.py")
        with tempfile.TemporaryDirectory() as td:
            listing_dir = Path(td) / "listing"
            legacy = listing_dir / "pack" / "pack.json"
            base = listing_dir / "pack" / "pack_render.json"
            art = listing_dir / "pack" / "pack_render_art.json"
            write_pack(legacy, "legacy")
            write_pack(base, "base")
            write_pack(art, "art")
            os.utime(legacy, (400, 400))
            os.utime(base, (300, 300))
            os.utime(art, (200, 200))

            pack, path = mod.resolve_export_pack(listing_dir)

            self.assertEqual(base.resolve(), path.resolve())
            self.assertEqual("base", pack["blocks"][0]["id"])

    def test_no_manifest_uses_render_pack_before_pack_json(self):
        mod = load_tool("tools/upscale_final.py")
        with tempfile.TemporaryDirectory() as td:
            listing_dir = Path(td) / "listing"
            legacy = listing_dir / "pack" / "pack.json"
            base = listing_dir / "pack" / "pack_render.json"
            write_pack(legacy, "legacy")
            write_pack(base, "base")

            pack, path = mod.resolve_export_pack(listing_dir)

            self.assertEqual(base.resolve(), path.resolve())
            self.assertEqual("base", pack["blocks"][0]["id"])

    def test_manifest_run_pack_snapshot_path_wins_over_task_pack_path_when_identical(self):
        mod = load_tool("tools/upscale_final.py")
        with tempfile.TemporaryDirectory() as td:
            listing_dir = Path(td) / "listing"
            original = listing_dir / "pack" / "pack_render_art.json"
            snapshot = listing_dir / "render_runs" / "r1" / "pack_render_art.json"
            data = write_pack(original, "same")
            snapshot.parent.mkdir(parents=True)
            snapshot.write_text(json.dumps(data, indent=2), encoding="utf-8")
            manifest_path = listing_dir / "render_manifest.json"
            manifest_path.write_text(
                json.dumps(
                    {
                        "run": {"pack_snapshot_path": str(snapshot)},
                        "tasks": {"L1_01_d1": {"pack_path": str(original)}},
                    }
                ),
                encoding="utf-8",
            )

            pack, path = mod.resolve_export_pack(listing_dir, manifest_path)

            self.assertEqual(snapshot.resolve(), path.resolve())
            self.assertEqual("same", pack["blocks"][0]["id"])

    def test_manifest_run_pack_snapshot_string_wins_without_task_paths(self):
        mod = load_tool("tools/upscale_final.py")
        with tempfile.TemporaryDirectory() as td:
            listing_dir = Path(td) / "listing"
            snapshot = listing_dir / "render_runs" / "r1" / "pack_snapshot.json"
            write_pack(snapshot, "snapshot")
            manifest_path = listing_dir / "render_manifest.json"
            manifest_path.write_text(
                json.dumps({"run": {"pack_snapshot": str(snapshot)}, "tasks": {}}),
                encoding="utf-8",
            )

            pack, path = mod.resolve_export_pack(listing_dir, manifest_path)

            self.assertEqual(snapshot.resolve(), path.resolve())
            self.assertEqual("snapshot", pack["blocks"][0]["id"])

    def test_manifest_run_pack_path_used_before_task_paths_when_identical(self):
        mod = load_tool("tools/upscale_final.py")
        with tempfile.TemporaryDirectory() as td:
            listing_dir = Path(td) / "listing"
            run_pack = listing_dir / "render_runs" / "r1" / "pack_render.json"
            task_pack = listing_dir / "pack" / "pack_render.json"
            data = write_pack(run_pack, "run")
            task_pack.parent.mkdir(parents=True)
            task_pack.write_text(json.dumps(data), encoding="utf-8")
            manifest_path = listing_dir / "render_manifest.json"
            manifest_path.write_text(
                json.dumps(
                    {
                        "run": {"pack_path": str(run_pack)},
                        "tasks": {"L1_01_d1": {"pack_path": str(task_pack)}},
                    }
                ),
                encoding="utf-8",
            )

            pack, path = mod.resolve_export_pack(listing_dir, manifest_path)

            self.assertEqual(run_pack.resolve(), path.resolve())
            self.assertEqual("run", pack["blocks"][0]["id"])

    def test_manifest_snapshot_and_task_path_content_mismatch_fails_closed(self):
        mod = load_tool("tools/upscale_final.py")
        with tempfile.TemporaryDirectory() as td:
            listing_dir = Path(td) / "listing"
            snapshot = listing_dir / "render_runs" / "r1" / "pack_render_art.json"
            original = listing_dir / "pack" / "pack_render_art.json"
            write_pack(snapshot, "snapshot")
            write_pack(original, "original")
            manifest_path = listing_dir / "render_manifest.json"
            manifest_path.write_text(
                json.dumps(
                    {
                        "run": {"pack_snapshot_path": str(snapshot)},
                        "tasks": {"L1_01_d1": {"pack_path": str(original)}},
                    }
                ),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "manifest pack content disagreement"):
                mod.resolve_export_pack(listing_dir, manifest_path)

    def test_manifest_rejects_ambiguous_run_snapshot_declarations(self):
        mod = load_tool("tools/upscale_final.py")
        with tempfile.TemporaryDirectory() as td:
            listing_dir = Path(td) / "listing"
            first = listing_dir / "render_runs" / "r1" / "snapshot_a.json"
            second = listing_dir / "render_runs" / "r1" / "snapshot_b.json"
            write_pack(first, "a")
            write_pack(second, "b")
            manifest_path = listing_dir / "render_manifest.json"
            manifest_path.write_text(
                json.dumps({"run": {"pack_snapshot_path": str(first), "pack_snapshot": str(second)}, "tasks": {}}),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "pack content disagreement.*run.pack_snapshot"):
                mod.resolve_export_pack(listing_dir, manifest_path)

    def test_manifest_snapshot_and_run_pack_path_content_mismatch_fails_closed(self):
        mod = load_tool("tools/upscale_final.py")
        with tempfile.TemporaryDirectory() as td:
            listing_dir = Path(td) / "listing"
            snapshot = listing_dir / "render_runs" / "r1" / "snapshot.json"
            run_pack = listing_dir / "render_runs" / "r1" / "pack_render.json"
            write_pack(snapshot, "snapshot")
            write_pack(run_pack, "run")
            manifest_path = listing_dir / "render_manifest.json"
            manifest_path.write_text(
                json.dumps({"run": {"pack_snapshot_path": str(snapshot), "pack_path": str(run_pack)}, "tasks": {}}),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "pack content disagreement.*run.pack_path"):
                mod.resolve_export_pack(listing_dir, manifest_path)

    def test_manifest_snapshot_run_and_task_paths_identical_content_selects_snapshot(self):
        mod = load_tool("tools/upscale_final.py")
        with tempfile.TemporaryDirectory() as td:
            listing_dir = Path(td) / "listing"
            snapshot = listing_dir / "render_runs" / "r1" / "snapshot.json"
            run_pack = listing_dir / "render_runs" / "r1" / "pack_render.json"
            task_pack = listing_dir / "pack" / "pack_render.json"
            data = write_pack(snapshot, "same")
            write_pack(run_pack, "placeholder")
            write_pack(task_pack, "placeholder")
            run_pack.write_text(json.dumps(data, indent=1), encoding="utf-8")
            task_pack.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
            manifest_path = listing_dir / "render_manifest.json"
            manifest_path.write_text(
                json.dumps(
                    {
                        "run": {"pack_snapshot_path": str(snapshot), "pack_path": str(run_pack)},
                        "tasks": {"L1_01_d1": {"pack_path": str(task_pack)}},
                    }
                ),
                encoding="utf-8",
            )

            pack, path = mod.resolve_export_pack(listing_dir, manifest_path)

            self.assertEqual(snapshot.resolve(), path.resolve())
            self.assertEqual("same", pack["blocks"][0]["id"])

    def test_manifest_two_snapshot_aliases_identical_content_selects_snapshot_path(self):
        mod = load_tool("tools/upscale_final.py")
        with tempfile.TemporaryDirectory() as td:
            listing_dir = Path(td) / "listing"
            first = listing_dir / "render_runs" / "r1" / "snapshot_a.json"
            second = listing_dir / "render_runs" / "r1" / "snapshot_b.json"
            data = write_pack(first, "same")
            second.parent.mkdir(parents=True, exist_ok=True)
            second.write_text(json.dumps(data, indent=2), encoding="utf-8")
            manifest_path = listing_dir / "render_manifest.json"
            manifest_path.write_text(
                json.dumps({"run": {"pack_snapshot_path": str(first), "pack_snapshot": str(second)}, "tasks": {}}),
                encoding="utf-8",
            )

            pack, path = mod.resolve_export_pack(listing_dir, manifest_path)

            self.assertEqual(first.resolve(), path.resolve())
            self.assertEqual("same", pack["blocks"][0]["id"])

    def test_manifest_two_snapshot_aliases_mismatch_fails_closed(self):
        mod = load_tool("tools/upscale_final.py")
        with tempfile.TemporaryDirectory() as td:
            listing_dir = Path(td) / "listing"
            first = listing_dir / "render_runs" / "r1" / "snapshot_a.json"
            second = listing_dir / "render_runs" / "r1" / "snapshot_b.json"
            write_pack(first, "a")
            write_pack(second, "b")
            manifest_path = listing_dir / "render_manifest.json"
            manifest_path.write_text(
                json.dumps({"run": {"pack_snapshot_path": str(first), "pack_snapshot": str(second)}, "tasks": {}}),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "pack content disagreement.*run.pack_snapshot"):
                mod.resolve_export_pack(listing_dir, manifest_path)

    def test_explicit_manifest_outside_listing_is_rejected_even_when_pack_exists_beside_it(self):
        mod = load_tool("tools/upscale_final.py")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            listing_dir = root / "listing"
            external_dir = root / "external"
            external_pack = external_dir / "pack_render.json"
            write_pack(external_pack, "external")
            manifest_path = external_dir / "render_manifest.json"
            manifest_path.write_text(
                json.dumps({"run": {"pack_path": str(external_pack)}, "tasks": {}}),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "manifest path escapes listing_dir"):
                mod.resolve_export_pack(listing_dir, manifest_path)

    def test_manifest_pack_disagreement_fails_closed(self):
        mod = load_tool("tools/upscale_final.py")
        with tempfile.TemporaryDirectory() as td:
            listing_dir = Path(td) / "listing"
            first = listing_dir / "render_runs" / "r1" / "pack_a.json"
            second = listing_dir / "render_runs" / "r1" / "pack_b.json"
            first.parent.mkdir(parents=True)
            first.write_text(json.dumps({"blocks": [{"id": "a"}]}), encoding="utf-8")
            second.write_text(json.dumps({"blocks": [{"id": "b"}]}), encoding="utf-8")
            manifest_path = listing_dir / "render_manifest.json"
            manifest_path.write_text(
                json.dumps(
                    {
                        "tasks": {
                            "L1_01_d1": {"pack_path": str(first)},
                            "L1_02_d1": {"pack_path": str(second)},
                        }
                    }
                ),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "pack content disagreement.*tasks.L1_02_d1.pack_path"):
                mod.resolve_export_pack(listing_dir, manifest_path)

    def test_upscale_preflight_blocks_non_square_classification_without_writes(self):
        mod = load_tool("tools/upscale_final.py")
        with tempfile.TemporaryDirectory() as td:
            listing_dir = Path(td) / "listing"
            outdir = listing_dir / "out"
            pack_dir = listing_dir / "pack"
            outdir.mkdir(parents=True)
            pack_dir.mkdir()
            Image.new("RGB", (1024, 1536), "white").save(outdir / "L1_13_d1.png")
            (pack_dir / "pack.json").write_text(
                json.dumps(
                    {
                        "listing": "L1",
                        "blocks": [
                            {"id": "01", "section": "hero", "output": "1000x1000"},
                            {"id": "13", "section": "phanloai", "output": "2000x2000"},
                        ],
                    }
                ),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "classification render must be square"):
                mod.export_listing(listing_dir)

            self.assertFalse((listing_dir / "final").exists())
            self.assertFalse((listing_dir / "final_jpg").exists())

    def test_export_jpg_under_limit_preserves_dimensions(self):
        mod = load_tool("tools/upscale_final.py")
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "final.png"
            dest = Path(td) / "upload.jpg"
            Image.new("RGB", (1200, 900), "white").save(src)

            size = mod.export_jpg_under_limit(src, dest, quality=85, max_bytes=2 * 1024 * 1024)

            self.assertLessEqual(size, 2 * 1024 * 1024)
            self.assertTrue(dest.is_file())
            with Image.open(dest) as im:
                self.assertEqual(im.format, "JPEG")
                self.assertEqual(im.size, (1200, 900))


if __name__ == "__main__":
    unittest.main()
