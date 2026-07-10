import unittest
import importlib.util
import json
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

    def test_manifest_pack_disagreement_fails_closed(self):
        mod = load_tool("tools/upscale_final.py")
        with tempfile.TemporaryDirectory() as td:
            listing_dir = Path(td) / "listing"
            first = listing_dir / "render_runs" / "r1" / "pack_a.json"
            second = listing_dir / "render_runs" / "r1" / "pack_b.json"
            first.parent.mkdir(parents=True)
            first.write_text(json.dumps({"blocks": []}), encoding="utf-8")
            second.write_text(json.dumps({"blocks": []}), encoding="utf-8")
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

            with self.assertRaisesRegex(ValueError, "manifest pack_path disagreement"):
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
