import importlib.util
import os
import struct
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load_render_farm():
    path = ROOT / "tools" / "render_farm.py"
    spec = importlib.util.spec_from_file_location("render_farm", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def png_bytes(width, height):
    return (
        b"\x89PNG\r\n\x1a\n"
        + struct.pack(">I", 13)
        + b"IHDR"
        + struct.pack(">II", width, height)
        + b"\x08\x02\x00\x00\x00"
        + b"\x00\x00\x00\x00"
    )


class RenderFarmTests(unittest.TestCase):
    def test_validate_png_rejects_missing_and_corrupt_outputs(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ok, msg, size = mod.validate_png(root / "missing.png", "1024x1024")
            self.assertFalse(ok)
            self.assertIn("missing", msg.lower())
            self.assertIsNone(size)

            corrupt = root / "bad.png"
            corrupt.write_bytes(b"not png")
            ok, msg, size = mod.validate_png(corrupt, "1024x1024")
            self.assertFalse(ok)
            self.assertIn("png", msg.lower())
            self.assertIsNone(size)

    def test_validate_png_accepts_matching_aspect_png(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "ok.png"
            path.write_bytes(png_bytes(1254, 1254))

            ok, msg, size = mod.validate_png(path, "1024x1024")

            self.assertTrue(ok, msg)
            self.assertEqual(size, (1254, 1254))

    def test_force_rerender_ignores_done_manifest(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            out = root / "out.png"
            out.write_bytes(png_bytes(1254, 1254))
            identity = {
                "prompt_hash": "abc",
                "source_hash": "def",
                "source_order": [],
                "requested_size": "1024x1024",
                "pack_hash": "pack",
                "policy_hash": "policy",
                "backend_hash": "backend",
                "template_hash": "template",
                "model_id": "model",
                "task_identity_hash": "identity",
            }
            task = {
                "task_id": "L1_02_d1",
                "prompt_hash": "abc",
                "source_hash": "def",
                "identity": identity,
                "output_path": str(out),
                "size": "1024x1024",
            }
            man = mod.Manifest(str(root / "manifest.json"))
            man.put(
                "L1_02_d1",
                {
                    "status": "done",
                    "prompt_hash": "abc",
                    "source_hash": "def",
                    "identity": identity,
                    "output_hash": mod.file_sha12(out),
                },
            )

            self.assertTrue(mod.is_done(task, man))
            self.assertFalse(mod.is_done(task, man, force=True))

    def test_source_content_change_invalidates_resume_even_when_size_and_mtime_match(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            first = Path(td) / "a.png"
            first.write_bytes(b"aaaa")
            old_mtime = first.stat().st_mtime
            hash_a = mod.ordered_source_hash([str(first)])

            first.write_bytes(b"bbbb")
            os.utime(first, (old_mtime, old_mtime))

            self.assertNotEqual(hash_a, mod.ordered_source_hash([str(first)]))

    def test_source_order_change_invalidates_resume(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            first = root / "a.png"
            second = root / "b.png"
            first.write_bytes(b"same")
            second.write_bytes(b"same")

            self.assertNotEqual(
                mod.ordered_source_hash([str(first), str(second)]),
                mod.ordered_source_hash([str(second), str(first)]),
            )

    def test_task_identity_includes_execution_contract(self):
        mod = load_render_farm()

        identity = mod.build_task_identity(
            {
                "prompt_hash": "p",
                "source_hash": "s",
                "source_order": ["a.png"],
                "size": "1024x1024",
                "policy_hash": "policy",
            },
            pack_hash="pack",
            backend_hash="backend",
            template_hash="template",
            model_id="gpt-image-2",
        )

        self.assertEqual("1024x1024", identity["requested_size"])
        self.assertEqual("policy", identity["policy_hash"])
        self.assertEqual("pack", identity["pack_hash"])
        self.assertEqual("backend", identity["backend_hash"])
        self.assertEqual("template", identity["template_hash"])
        self.assertEqual("gpt-image-2", identity["model_id"])
        self.assertIn("task_identity_hash", identity)

    def test_identity_contract_changes_invalidate_resume(self):
        mod = load_render_farm()
        base_task = {
            "prompt_hash": "p",
            "source_hash": "s",
            "source_order": ["a.png"],
            "size": "1024x1024",
            "policy_hash": "policy",
        }

        base = mod.build_task_identity(base_task, "pack", "backend", "template", "model")

        for field, task_override, arg_override in [
            ("size", {"size": "1024x1536"}, {}),
            ("policy_hash", {"policy_hash": "policy2"}, {}),
            ("backend_hash", {}, {"backend_hash": "backend2"}),
        ]:
            changed_task = {**base_task, **task_override}
            args = {"pack_hash": "pack", "backend_hash": "backend", "template_hash": "template", "model_id": "model", **arg_override}
            with self.subTest(field=field):
                changed = mod.build_task_identity(changed_task, **args)
                self.assertNotEqual(base["task_identity_hash"], changed["task_identity_hash"])

    def test_corrupt_or_replaced_output_invalidates_resume(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            out = root / "out.png"
            out.write_bytes(png_bytes(1254, 1254))
            identity = mod.build_task_identity(
                {"prompt_hash": "p", "source_hash": "s", "source_order": [], "size": "1024x1024"},
                "pack",
                "backend",
                "template",
                "model",
            )
            task = {
                "task_id": "L1_02_d1",
                "listing_id": "L1",
                "pack_path": "pack.json",
                "prompt_hash": "p",
                "source_hash": "s",
                "identity": identity,
                "output_path": str(out),
                "size": "1024x1024",
            }
            man = mod.Manifest(str(root / "manifest.json"))
            man.put("L1_02_d1", {**mod._rec(task), "status": "done", "output_hash": mod.file_sha12(out)})

            self.assertTrue(mod.is_done(task, man))

            out.write_bytes(b"not png")
            self.assertFalse(mod.is_done(task, man))

            out.write_bytes(png_bytes(1254, 1254) + b"changed")
            self.assertFalse(mod.is_done(task, man))

    def test_legacy_done_record_without_identity_or_output_hash_fails_safe(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            out = root / "out.png"
            out.write_bytes(png_bytes(1254, 1254))
            identity = mod.build_task_identity(
                {"prompt_hash": "p", "source_hash": "s", "source_order": [], "size": "1024x1024"},
                "pack",
                "backend",
                "template",
                "model",
            )
            task = {
                "task_id": "L1_02_d1",
                "prompt_hash": "p",
                "source_hash": "s",
                "identity": identity,
                "output_path": str(out),
                "size": "1024x1024",
            }
            man = mod.Manifest(str(root / "manifest.json"))
            man.put("L1_02_d1", {"status": "done", "prompt_hash": "p", "source_hash": "s"})

            self.assertFalse(mod.is_done(task, man))

    def test_build_backend_cmd_uses_python_backend_not_bash(self):
        mod = load_render_farm()
        task = {
            "prompt": "prompt",
            "output_path": "out.png",
            "size": "1024x1024",
            "files": ["raw.png"],
        }

        cmd = mod.build_backend_cmd(task, "tools/gpt_image_2_composite.py", "--input")

        self.assertNotEqual(cmd[0].lower(), "bash")
        self.assertIn("gpt_image_2_composite.py", " ".join(cmd))
        self.assertIn("--input", cmd)

    def test_build_backend_cmd_passes_backend_timeout_retry_and_single_pass(self):
        mod = load_render_farm()
        task = {
            "prompt": "prompt",
            "output_path": "out.png",
            "size": "1024x1024",
            "files": ["raw.png"],
        }

        cmd = mod.build_backend_cmd(
            task,
            "tools/gpt_image_2_composite.py",
            "--input",
            backend_timeout_sec=900,
            backend_retries=1,
            single_pass=True,
        )

        self.assertIn("--timeout-sec", cmd)
        self.assertIn("900", cmd)
        self.assertIn("--retries", cmd)
        self.assertIn("1", cmd)
        self.assertIn("--single-pass", cmd)

    def test_codex_native_serializes_by_default_to_avoid_generated_image_race(self):
        mod = load_render_farm()

        self.assertEqual(mod.effective_codex_kmax(4, allow_parallel_codex=False), 1)
        self.assertEqual(mod.effective_codex_kmax(1, allow_parallel_codex=False), 1)
        self.assertEqual(mod.effective_codex_kmax(4, allow_parallel_codex=True), 4)

    def test_run_lock_refuses_second_holder(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            lock_path = Path(td) / ".render.lock"
            first = mod.RunLock(lock_path)
            first.acquire()
            try:
                second = mod.RunLock(lock_path)
                with self.assertRaises(RuntimeError):
                    second.acquire()
            finally:
                first.release()

    def test_run_lock_recovers_dead_pid_lock(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            lock_path = Path(td) / ".render.lock"
            lock_path.write_text("pid=999999\nstarted=old\n", encoding="utf-8")
            lock = mod.RunLock(lock_path)

            lock.acquire()

            try:
                self.assertTrue(lock.acquired)
                self.assertIn("pid=", lock_path.read_text(encoding="utf-8"))
            finally:
                lock.release()

    def test_listing_dir_prefers_fresh_art_pack_but_not_stale_art_pack(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            listing = Path(td) / "listings" / "L1"
            pack_dir = listing / "pack"
            pack_dir.mkdir(parents=True)
            raw = listing / "raw"
            out = listing / "out"
            base = pack_dir / "pack_render.json"
            art = pack_dir / "pack_render_art.json"
            base.write_text("{}", encoding="utf-8")
            art.write_text("{}", encoding="utf-8")
            os.utime(base, (100, 100))
            os.utime(art, (200, 200))

            pack, src, out_dir = mod.resolve_listing_dir(str(listing))

            self.assertEqual(Path(pack), art)
            self.assertEqual(Path(src), raw)
            self.assertEqual(Path(out_dir), out)

            os.utime(base, (300, 300))
            os.utime(art, (200, 200))

            pack, _, _ = mod.resolve_listing_dir(str(listing))

            self.assertEqual(Path(pack), base)


if __name__ == "__main__":
    unittest.main()
