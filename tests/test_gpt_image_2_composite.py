import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
INPUT_TEXT = "Ti\u1ebfng Vi\u1ec7t >= 55% -- 2x500ML"


def load_backend():
    path = ROOT / "tools" / "gpt_image_2_composite.py"
    spec = importlib.util.spec_from_file_location("gpt_image_2_composite", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class GptImageCompositeBackendTests(unittest.TestCase):
    PNG_BYTES = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRfake"

    def test_single_pass_prompt_forbids_self_review_and_regeneration(self):
        mod = load_backend()

        prompt = mod.build_full_prompt("Make a cover.", ["prod1.png"], "1024x1024", single_pass=True)

        self.assertIn("EXACTLY ONE image_gen call", prompt)
        self.assertIn("exactly one image_gen", prompt.lower())
        self.assertIn("Do not scan", prompt)
        self.assertIn("global generated_images", prompt)
        self.assertIn("Backend provenance parser", prompt)
        self.assertIn("Do not critique", prompt)
        self.assertIn("Do not regenerate", prompt)
        self.assertNotIn("copy that first generated image to out.png", prompt)

    def test_allow_self_review_prompt_does_not_force_single_pass_exit(self):
        mod = load_backend()

        prompt = mod.build_full_prompt("Make a cover.", ["prod1.png"], "1024x1024", single_pass=False)

        self.assertNotIn("EXACTLY ONE image_gen call", prompt)
        self.assertIn("native image generation", prompt)

    def test_extracts_exact_generated_image_path(self):
        mod = load_backend()

        output = "generated image: C:\\tmp\\generated_images\\ig_123.png\n"

        self.assertEqual([Path(r"C:\tmp\generated_images\ig_123.png")], mod.extract_generated_artifacts(output))

    def test_extracts_posix_generated_image_path_and_deduplicates_exact_repeat(self):
        mod = load_backend()

        output = (
            "image generated: /tmp/codex/generated_images/ig_abc.png\n"
            "saved artifact /tmp/codex/generated_images/ig_abc.png\n"
        )

        self.assertEqual([Path("/tmp/codex/generated_images/ig_abc.png")], mod.extract_generated_artifacts(output))

    def test_ambiguous_session_artifacts_fail_closed(self):
        mod = load_backend()

        output = "generated image: C:\\x\\ig_1.png\ngenerated image: C:\\x\\ig_2.png\n"

        with self.assertRaisesRegex(RuntimeError, "exactly one"):
            mod.select_session_artifact(output, 0)

    def test_select_session_artifact_rejects_old_and_non_png_artifacts(self):
        mod = load_backend()

        with tempfile.TemporaryDirectory() as td:
            old_png = Path(td) / "generated_images" / "old.png"
            old_png.parent.mkdir()
            old_png.write_bytes(self.PNG_BYTES)
            old_png.touch()
            after_write_ns = old_png.stat().st_mtime_ns + mod.FS_MTIME_TOLERANCE_NS + 1

            with self.assertRaisesRegex(RuntimeError, "older than session"):
                mod.select_session_artifact(f"generated image: {old_png}\n", after_write_ns)

            txt = Path(td) / "generated_images" / "not_png.png"
            txt.write_text("not a png", encoding="utf-8")

            with self.assertRaisesRegex(RuntimeError, "valid PNG"):
                mod.select_session_artifact(f"generated image: {txt}\n", 0)

    def test_run_codex_copies_exact_selected_artifact_and_writes_provenance(self):
        mod = load_backend()
        original_run = mod.subprocess.run
        calls = []

        class Result:
            returncode = 0
            stderr = ""

            def __init__(self, stdout):
                self.stdout = stdout

        def fake_run(cmd, **kwargs):
            calls.append((cmd, kwargs))
            work = Path(cmd[cmd.index("-C") + 1])
            generated = work / "generated_images" / "ig_selected.png"
            generated.parent.mkdir()
            generated.write_bytes(self.PNG_BYTES)
            (work / "out.png").write_bytes(b"\x89PNG\r\n\x1a\nwrong")
            return Result(f"generated image: {generated}\n")

        mod.subprocess.run = fake_run
        try:
            with tempfile.TemporaryDirectory() as td:
                out = Path(td) / "requested.png"
                rc = mod.run_codex(INPUT_TEXT, out, "1024x1024", [], 5, 1)
                provenance_path = out.with_suffix(out.suffix + ".provenance.json")
                provenance = json.loads(provenance_path.read_text(encoding="utf-8"))

                self.assertEqual(rc, 0)
                self.assertEqual(out.read_bytes(), self.PNG_BYTES)
                self.assertEqual(provenance["output_path"], str(out.resolve()))
        finally:
            mod.subprocess.run = original_run

        self.assertEqual(Path(provenance["generated_artifact"]).name, "ig_selected.png")
        self.assertEqual(provenance["generated_hash"], provenance["output_hash"])
        self.assertIn("session_id", provenance)
        self.assertIn("run_started_at", provenance)
        self.assertIn("run_finished_at", provenance)
        self.assertIn("workdir", provenance)
        self.assertEqual(calls[0][1]["encoding"], "utf-8")
        self.assertIn("Ti\u1ebfng Vi\u1ec7t", calls[0][1]["input"])

    def test_retry_attempts_use_distinct_workdirs_and_do_not_select_prior_artifact(self):
        mod = load_backend()
        original_run = mod.subprocess.run
        calls = []
        first_generated = []

        class Result:
            returncode = 0
            stderr = ""

            def __init__(self, stdout):
                self.stdout = stdout

        def fake_run(cmd, **kwargs):
            work = Path(cmd[cmd.index("-C") + 1])
            calls.append(work)
            generated = work / "generated_images" / ("ig_%d.png" % len(calls))
            generated.parent.mkdir()
            generated.write_bytes(self.PNG_BYTES)
            if len(calls) == 1:
                first_generated.append(generated)
                return Result(f"generated image: {generated}\ngenerated image: {work / 'generated_images' / 'other.png'}\n")
            return Result(f"generated image: {generated}\n")

        mod.subprocess.run = fake_run
        try:
            with tempfile.TemporaryDirectory() as td:
                out = Path(td) / "requested.png"
                rc = mod.run_codex("Make image", out, "1024x1024", [], 5, 2)
                provenance = json.loads(out.with_suffix(out.suffix + ".provenance.json").read_text(encoding="utf-8"))
        finally:
            mod.subprocess.run = original_run

        self.assertEqual(rc, 0)
        self.assertEqual(len(calls), 2)
        self.assertNotEqual(calls[0], calls[1])
        self.assertNotEqual(Path(provenance["generated_artifact"]), first_generated[0])

    def test_codex_command_does_not_put_prompt_on_argv_and_uses_full_access_sandbox(self):
        mod = load_backend()

        cmd = mod.build_codex_cmd(Path("work"), [Path("work") / "prod1.png"], effort=None, sandbox="danger-full-access")

        self.assertEqual(cmd[:2], ["codex", "exec"])
        self.assertIn("-s", cmd)
        self.assertIn("danger-full-access", cmd)
        self.assertIn("--image", cmd)
        self.assertNotIn("Make a cover.", cmd)
        self.assertEqual(cmd[-2], "--image")

    def test_run_codex_pipes_prompt_as_utf8_stdin(self):
        mod = load_backend()
        calls = []
        original_run = mod.subprocess.run

        class Result:
            returncode = 0
            stdout = ""
            stderr = ""

        def fake_run(cmd, **kwargs):
            calls.append((cmd, kwargs))
            work = Path(cmd[cmd.index("-C") + 1])
            generated = work / "generated_images" / "ig_utf8.png"
            generated.parent.mkdir()
            generated.write_bytes(self.PNG_BYTES)
            Result.stdout = "generated image: %s\n" % generated
            return Result()

        mod.subprocess.run = fake_run
        try:
            with tempfile.TemporaryDirectory() as td:
                out = Path(td) / "out.png"
                rc = mod.run_codex(INPUT_TEXT, out, "1024x1024", [], 5, 1)
        finally:
            mod.subprocess.run = original_run

        self.assertEqual(rc, 0)
        self.assertEqual(calls[0][1]["encoding"], "utf-8")
        self.assertEqual(calls[0][1]["errors"], "replace")
        self.assertIn("Ti\u1ebfng Vi\u1ec7t", calls[0][1]["input"])


if __name__ == "__main__":
    unittest.main()
