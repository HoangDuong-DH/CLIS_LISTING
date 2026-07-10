import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

import tools.preqc_sheet as preqc_sheet


class PreqcSheetTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.listing_id = "123456789"
        self.listing_dir = self.root / "listings" / self.listing_id
        for name in ("pack", "raw", "out", "final", "preqc"):
            (self.listing_dir / name).mkdir(parents=True, exist_ok=True)

        self.raw_source = self.listing_dir / "raw" / "source.png"
        self.raw_logo = self.listing_dir / "raw" / "logo.png"
        self.out_render = self.listing_dir / "out" / f"{self.listing_id}_01_d1.png"
        self.final_render = self.listing_dir / "final" / f"{self.listing_id}_01_d1.png"
        self.art_pack = self.listing_dir / "pack" / "pack_render_art.json"
        self.guessed_pack = self.listing_dir / "pack" / "pack_render.json"
        self.manifest_path = self.listing_dir / "render_manifest.json"

        self._png(self.raw_source, "red")
        self._png(self.raw_logo, "blue")
        self._png(self.out_render, "green")
        self._png(self.final_render, "yellow")

        self.pack = {
            "listing": self.listing_id,
            "blocks": [
                {
                    "id": "01",
                    "source_images": [
                        {"file": "source.png"},
                        {"file": "logo.png"},
                    ],
                }
            ],
        }
        self.guessed_pack.write_text(
            json.dumps({"listing": self.listing_id, "blocks": []}),
            encoding="utf-8",
        )
        self.art_pack.write_text(json.dumps(self.pack), encoding="utf-8")
        self.tasks = {
            f"{self.listing_id}_01_d1": {
                "task_id": f"{self.listing_id}_01_d1",
                "listing_id": self.listing_id,
                "pack_path": self._repoish(self.art_pack),
                "output_path": self._repoish(self.out_render),
                "status": "done",
            }
        }
        self.manifest = {"run": {"pack_path": self._repoish(self.art_pack)}, "tasks": self.tasks}
        self.manifest_path.write_text(json.dumps(self.manifest), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def _png(self, path, color):
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (32, 24), color).save(path)

    def _repoish(self, path):
        return str(path.relative_to(self.root)).replace("/", "\\")

    def test_missing_render_is_hard_error(self):
        self.out_render.unlink()
        self.final_render.unlink()

        with self.assertRaisesRegex(RuntimeError, "missing render"):
            preqc_sheet.build_sheets(self.listing_dir, self.pack, self.tasks)

        self.assertEqual([], list((self.listing_dir / "preqc").glob("*.png")))

    def test_manifest_pack_path_wins_over_guessed_pack(self):
        pack, pack_path, manifest = preqc_sheet.resolve_preqc_inputs(
            self.listing_dir, self.manifest_path
        )

        self.assertEqual(self.art_pack.resolve(), pack_path.resolve())
        self.assertEqual(["01"], [block["id"] for block in pack["blocks"]])
        self.assertEqual(self.manifest["tasks"].keys(), manifest["tasks"].keys())

    def test_manifest_output_path_is_used_instead_of_first_d_file(self):
        stray = self.listing_dir / "final" / f"{self.listing_id}_01_d0.png"
        self._png(stray, "black")
        sheets = preqc_sheet.build_sheets(self.listing_dir, self.pack, self.tasks)

        self.assertEqual([str(self.listing_dir / "preqc" / f"{self.listing_id}_01_sheet.png")], sheets["sheet_paths"])

    def test_missing_raw_source_is_hard_error(self):
        self.raw_source.unlink()

        with self.assertRaisesRegex(RuntimeError, "missing raw source"):
            preqc_sheet.build_sheets(self.listing_dir, self.pack, self.tasks)

        self.assertEqual([], list((self.listing_dir / "preqc").glob("*.png")))

    def test_cli_failure_writes_hold_report(self):
        report = self.listing_dir / "preqc" / "preqc_report.json"
        self.out_render.unlink()
        self.final_render.unlink()

        result = subprocess.run(
            [
                sys.executable,
                str(Path(preqc_sheet.__file__).resolve()),
                "--listing-dir",
                str(self.listing_dir),
                "--manifest",
                str(self.manifest_path),
                "--report",
                str(report),
            ],
            cwd=self.root,
            capture_output=True,
            text=True,
        )

        self.assertNotEqual(0, result.returncode)
        data = json.loads(report.read_text(encoding="utf-8"))
        self.assertEqual("HOLD", data["status"])
        self.assertEqual([f"{self.listing_id}_01_d1"], data["expected_blocks"])
        self.assertIn(str(self.out_render), data["missing_renders"])

    def test_manifest_bound_empty_tasks_is_hard_error(self):
        self.manifest_path.write_text(
            json.dumps({"run": {"pack_path": self._repoish(self.art_pack)}, "tasks": {}}),
            encoding="utf-8",
        )

        with self.assertRaisesRegex(RuntimeError, "manifest tasks.*empty"):
            preqc_sheet.resolve_preqc_inputs(self.listing_dir, self.manifest_path)

        self.assertEqual([], list((self.listing_dir / "preqc").glob("*.png")))

    def test_legacy_no_manifest_still_derives_pack_blocks(self):
        self.guessed_pack.write_text(json.dumps(self.pack), encoding="utf-8")

        pack, pack_path, manifest = preqc_sheet.resolve_preqc_inputs(self.listing_dir)
        sheets = preqc_sheet.build_sheets(self.listing_dir, pack, manifest.get("tasks") or {})

        self.assertEqual(self.guessed_pack.resolve(), pack_path.resolve())
        self.assertEqual([str(self.listing_dir / "preqc" / f"{self.listing_id}_01_sheet.png")], sheets["sheet_paths"])

    def test_cli_writes_hold_report_for_pack_path_disagreement(self):
        report = self.listing_dir / "preqc" / "preqc_report.json"
        bad_manifest = {
            "run": {"pack_path": self._repoish(self.art_pack)},
            "tasks": {
                f"{self.listing_id}_01_d1": {
                    **self.tasks[f"{self.listing_id}_01_d1"],
                    "pack_path": self._repoish(self.guessed_pack),
                }
            },
        }
        self.manifest_path.write_text(json.dumps(bad_manifest), encoding="utf-8")

        result = subprocess.run(
            [
                sys.executable,
                str(Path(preqc_sheet.__file__).resolve()),
                "--listing-dir",
                str(self.listing_dir),
                "--manifest",
                str(self.manifest_path),
                "--report",
                str(report),
            ],
            cwd=self.root,
            capture_output=True,
            text=True,
        )

        self.assertNotEqual(0, result.returncode)
        data = json.loads(report.read_text(encoding="utf-8"))
        self.assertEqual("HOLD", data["status"])
        self.assertIn("disagree", data["error"])
        self.assertEqual([f"{self.listing_id}_01_d1"], data["expected_blocks"])

    def test_cli_writes_hold_report_for_missing_pack(self):
        report = self.listing_dir / "preqc" / "preqc_report.json"
        missing_pack = self.listing_dir / "pack" / "missing_pack.json"
        task = {**self.tasks[f"{self.listing_id}_01_d1"], "pack_path": self._repoish(missing_pack)}
        self.manifest_path.write_text(json.dumps({"tasks": {task["task_id"]: task}}), encoding="utf-8")

        result = subprocess.run(
            [
                sys.executable,
                str(Path(preqc_sheet.__file__).resolve()),
                "--listing-dir",
                str(self.listing_dir),
                "--manifest",
                str(self.manifest_path),
                "--report",
                str(report),
            ],
            cwd=self.root,
            capture_output=True,
            text=True,
        )

        self.assertNotEqual(0, result.returncode)
        data = json.loads(report.read_text(encoding="utf-8"))
        self.assertEqual("HOLD", data["status"])
        self.assertIn("missing pack", data["error"])
        self.assertEqual(str(missing_pack), data["pack_path"])

    def test_rejects_unsafe_windows_paths(self):
        for unsafe in (r"C:foo\bar.png", r"C:\foo\bar.png", r"\\server\share\file.png", r"\rooted\file.png", r"..\escape.png"):
            with self.subTest(unsafe=unsafe):
                with self.assertRaisesRegex(RuntimeError, "unsafe"):
                    preqc_sheet.resolve_declared_path(unsafe, self.listing_dir)


if __name__ == "__main__":
    unittest.main()
