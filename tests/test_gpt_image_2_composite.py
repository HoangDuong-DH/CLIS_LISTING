import importlib.util
import hashlib
import json
import os
import threading
import struct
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

    @staticmethod
    def _sha256_hex(data):
        return hashlib.sha256(data).hexdigest()

    @classmethod
    def _fingerprint_text(cls, text):
        return cls._sha256_hex(text.encode("utf-8"))[:12]

    @classmethod
    def _source_hash(cls, inputs):
        digest = hashlib.sha256()
        for path in inputs:
            digest.update(Path(path).read_bytes())
        return digest.hexdigest()

    def _worker_contract(self, worker_id, prompt, inputs, output_path, artifact_name):
        return {
            "worker_id": worker_id,
            "prompt": prompt,
            "prompt_fingerprint": self._fingerprint_text(prompt),
            "source_hash": self._source_hash(inputs),
            "expected_output_path": Path(output_path),
            "artifact_name": artifact_name,
        }

    def _assert_worker_ownership(self, contract, result, record, seen_sessions, seen_workdirs):
        provenance = result["provenance"]
        expected_artifact = record["work"] / "generated_images" / contract["artifact_name"]
        expected_sidecar = Path(result["output"].with_suffix(result["output"].suffix + ".provenance.json"))

        self.assertEqual(contract["worker_id"], result["worker_id"])
        self.assertEqual(contract["worker_id"], record["worker_id"])
        self.assertEqual(contract["prompt_fingerprint"], self._fingerprint_text(record["requested_prompt"]))
        self.assertEqual(contract["source_hash"], record["source_hash"])
        self.assertEqual(contract["source_hash"], self._source_hash(record["inputs"]))
        self.assertEqual(contract["expected_output_path"], result["output"])
        self.assertEqual(str(contract["expected_output_path"].resolve()), provenance["output_path"])
        self.assertEqual(expected_artifact, Path(provenance["generated_artifact"]))
        self.assertEqual(expected_artifact, record["artifact"])
        self.assertEqual(record["payload_hash"], provenance["generated_hash"])
        self.assertEqual(record["payload_hash"], provenance["output_hash"])
        self.assertEqual(provenance["generated_hash"], provenance["output_hash"])
        self.assertEqual(expected_sidecar, result["sidecar"])
        self.assertTrue(result["sidecar"].is_file())
        self.assertNotIn(provenance["session_id"], seen_sessions)
        self.assertNotIn(provenance["workdir"], seen_workdirs)
        seen_sessions.add(provenance["session_id"])
        seen_workdirs.add(provenance["workdir"])

    def _generated_png(self, root, *parts):
        path = Path(root).joinpath("generated_images", *parts)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(self.PNG_BYTES)
        return path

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

    def test_extracts_quoted_backtick_and_unquoted_paths_with_spaces_and_punctuation(self):
        mod = load_backend()

        output = (
            'generated image: "C:\\tmp\\generated_images\\space name.png",\n'
            "generated image: 'C:\\tmp\\generated_images\\single quote.png'.\n"
            "generated image: `/tmp/codex/generated_images/back tick.png`;\n"
            "generated image: /tmp/codex/generated_images/unquoted space.png).\n"
        )

        self.assertEqual(
            [
                Path(r"C:\tmp\generated_images\space name.png"),
                Path(r"C:\tmp\generated_images\single quote.png"),
                Path("/tmp/codex/generated_images/back tick.png"),
                Path("/tmp/codex/generated_images/unquoted space.png"),
            ],
            mod.extract_generated_artifacts(output),
        )

    def test_rejects_png_prefix_tokens_without_truncating_to_existing_png(self):
        mod = load_backend()

        with tempfile.TemporaryDirectory() as td:
            valid = self._generated_png(td, "foo.png")
            invalid_tokens = (
                f'generated image: "{valid}.tmp"\n'
                f"generated image: {valid}123\n"
                f"generated image: {valid}.bak\n"
                f"generated image: {valid}/child\n"
            )

            self.assertEqual([], mod.extract_generated_artifacts(invalid_tokens))
            with self.assertRaises(RuntimeError):
                mod.select_session_artifact(invalid_tokens, 0)

    def test_select_deduplicates_same_resolved_artifact_identity(self):
        mod = load_backend()

        with tempfile.TemporaryDirectory() as td:
            source = self._generated_png(td, "same file.png")
            variant = str(source).replace(os.sep, "/")
            output = f"generated image: {source}\ngenerated image: `{variant}`\n"

            self.assertEqual(source.resolve(), mod.select_session_artifact(output, 0))

    def test_select_rejects_traversal_that_resolves_outside_generated_images(self):
        mod = load_backend()

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            outside = root / "outside.png"
            outside.write_bytes(self.PNG_BYTES)
            candidate = root / "generated_images" / ".." / "outside.png"

            with self.assertRaisesRegex(RuntimeError, "generated_images"):
                mod.select_session_artifact(f"generated image: {candidate}\n", 0)

    def test_select_rejects_traversal_into_different_generated_images_root(self):
        mod = load_backend()

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "a" / "generated_images").mkdir(parents=True)
            target = root / "b" / "generated_images" / "target.png"
            target.parent.mkdir(parents=True)
            target.write_bytes(self.PNG_BYTES)
            candidate = root / "a" / "generated_images" / ".." / ".." / "b" / "generated_images" / "target.png"

            with self.assertRaisesRegex(RuntimeError, "declared generated_images"):
                mod.select_session_artifact(f"generated image: {candidate}\n", 0)

    def test_select_rejects_relative_and_unc_artifact_paths(self):
        mod = load_backend()

        with self.assertRaisesRegex(RuntimeError, "local absolute"):
            mod.select_session_artifact("generated image: generated_images\\relative.png\n", 0)

        with self.assertRaisesRegex(RuntimeError, "local absolute"):
            mod.select_session_artifact("generated image: \\\\server\\share\\generated_images\\remote.png\n", 0)

    def test_select_rejects_symlink_escape_from_generated_images(self):
        mod = load_backend()

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            outside_dir = root / "outside"
            outside_dir.mkdir()
            escaped = outside_dir / "escape.png"
            escaped.write_bytes(self.PNG_BYTES)
            generated_dir = root / "generated_images"
            generated_dir.mkdir()
            link = generated_dir / "link.png"
            try:
                link.symlink_to(escaped)
            except (OSError, NotImplementedError):
                self.skipTest("symlink creation is not supported in this environment")

            with self.assertRaisesRegex(RuntimeError, "generated_images"):
                mod.select_session_artifact(f"generated image: {link}\n", 0)

    def test_select_rejects_symlink_escape_into_different_generated_images_root(self):
        mod = load_backend()

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            declared_root = root / "a" / "generated_images"
            declared_root.mkdir(parents=True)
            target = root / "b" / "generated_images" / "target.png"
            target.parent.mkdir(parents=True)
            target.write_bytes(self.PNG_BYTES)
            link = declared_root / "link.png"
            try:
                link.symlink_to(target)
            except (OSError, NotImplementedError):
                self.skipTest("symlink creation is not supported in this environment")

            with self.assertRaisesRegex(RuntimeError, "declared generated_images"):
                mod.select_session_artifact(f"generated image: {link}\n", 0)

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

    def test_sidecar_publish_failure_leaves_no_final_png(self):
        mod = load_backend()
        original_run = mod.subprocess.run
        original_replace = mod.os.replace

        class Result:
            returncode = 0
            stderr = ""

            def __init__(self, stdout):
                self.stdout = stdout

        def fake_run(cmd, **kwargs):
            work = Path(cmd[cmd.index("-C") + 1])
            generated = self._generated_png(work, "selected.png")
            return Result(f"generated image: {generated}\n")

        def fail_sidecar_replace(src, dst):
            if str(dst).endswith(".provenance.json"):
                raise OSError("sidecar replace failed")
            return original_replace(src, dst)

        mod.subprocess.run = fake_run
        mod.os.replace = fail_sidecar_replace
        try:
            with tempfile.TemporaryDirectory() as td:
                out = Path(td) / "requested.png"
                rc = mod.run_codex("Make image", out, "1024x1024", [], 5, 1)

                self.assertEqual(rc, 1)
                self.assertFalse(out.exists())
                self.assertFalse(out.with_suffix(out.suffix + ".provenance.json").exists())
        finally:
            mod.subprocess.run = original_run
            mod.os.replace = original_replace

    def test_output_publish_failure_rolls_back_published_sidecar(self):
        mod = load_backend()
        original_run = mod.subprocess.run
        original_replace = mod.os.replace

        class Result:
            returncode = 0
            stderr = ""

            def __init__(self, stdout):
                self.stdout = stdout

        def fake_run(cmd, **kwargs):
            work = Path(cmd[cmd.index("-C") + 1])
            generated = self._generated_png(work, "selected.png")
            return Result(f"generated image: {generated}\n")

        def fail_output_replace(src, dst):
            if str(dst).endswith("requested.png"):
                raise OSError("output replace failed")
            return original_replace(src, dst)

        mod.subprocess.run = fake_run
        mod.os.replace = fail_output_replace
        try:
            with tempfile.TemporaryDirectory() as td:
                out = Path(td) / "requested.png"
                rc = mod.run_codex("Make image", out, "1024x1024", [], 5, 1)

                self.assertEqual(rc, 1)
                self.assertFalse(out.exists())
                self.assertFalse(out.with_suffix(out.suffix + ".provenance.json").exists())
        finally:
            mod.subprocess.run = original_run
            mod.os.replace = original_replace

    def test_publication_oserror_retries_with_fresh_session(self):
        mod = load_backend()
        original_run = mod.subprocess.run
        original_replace = mod.os.replace
        calls = []
        failed_once = []

        class Result:
            returncode = 0
            stderr = ""

            def __init__(self, stdout):
                self.stdout = stdout

        def fake_run(cmd, **kwargs):
            work = Path(cmd[cmd.index("-C") + 1])
            calls.append(work)
            generated = self._generated_png(work, "selected.png")
            return Result(f"generated image: {generated}\n")

        def fail_first_sidecar_replace(src, dst):
            if str(dst).endswith(".provenance.json") and not failed_once:
                failed_once.append(True)
                raise OSError("sidecar replace failed once")
            return original_replace(src, dst)

        mod.subprocess.run = fake_run
        mod.os.replace = fail_first_sidecar_replace
        try:
            with tempfile.TemporaryDirectory() as td:
                out = Path(td) / "requested.png"
                rc = mod.run_codex("Make image", out, "1024x1024", [], 5, 2)
                provenance = json.loads(out.with_suffix(out.suffix + ".provenance.json").read_text(encoding="utf-8"))

                self.assertEqual(rc, 0)
                self.assertEqual(out.read_bytes(), self.PNG_BYTES)
                self.assertEqual(provenance["generated_hash"], provenance["output_hash"])
        finally:
            mod.subprocess.run = original_run
            mod.os.replace = original_replace

        self.assertEqual(len(calls), 2)
        self.assertNotEqual(calls[0], calls[1])

    def test_keep_log_failure_does_not_corrupt_valid_proven_pair(self):
        mod = load_backend()
        original_run = mod.subprocess.run
        original_atomic_copy = mod._atomic_copy

        class Result:
            returncode = 0
            stderr = ""

            def __init__(self, stdout):
                self.stdout = stdout

        def fake_run(cmd, **kwargs):
            work = Path(cmd[cmd.index("-C") + 1])
            generated = self._generated_png(work, "selected.png")
            return Result(f"generated image: {generated}\n")

        def fail_log_copy(src, dst):
            if str(dst).endswith(".codex.log"):
                raise OSError("log copy failed")
            return original_atomic_copy(src, dst)

        mod.subprocess.run = fake_run
        mod._atomic_copy = fail_log_copy
        try:
            with tempfile.TemporaryDirectory() as td:
                out = Path(td) / "requested.png"
                rc = mod.run_codex("Make image", out, "1024x1024", [], 5, 1, keep_log=True)
                provenance = json.loads(out.with_suffix(out.suffix + ".provenance.json").read_text(encoding="utf-8"))

                self.assertEqual(rc, 0)
                self.assertEqual(out.read_bytes(), self.PNG_BYTES)
                self.assertEqual(provenance["generated_hash"], provenance["output_hash"])
                self.assertFalse(out.with_suffix(".codex.log").exists())
        finally:
            mod.subprocess.run = original_run
            mod._atomic_copy = original_atomic_copy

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

    def test_two_worker_concurrent_sessions_keep_artifact_ownership_isolated(self):
        mod = load_backend()
        barrier = threading.Barrier(2)
        original_run = mod.subprocess.run
        contracts = {}
        records = {}
        record_lock = threading.Lock()

        class Result:
            returncode = 0
            stderr = ""

            def __init__(self, stdout):
                self.stdout = stdout

        def fake_run(cmd, **kwargs):
            work = Path(cmd[cmd.index("-C") + 1])
            prompt = kwargs["input"]
            barrier.wait(timeout=5)
            tag = "alpha" if "alpha" in prompt else "beta"
            artifact_name = contracts[tag]["artifact_name"]
            artifact = work / "generated_images" / artifact_name
            artifact.parent.mkdir(parents=True, exist_ok=True)
            payload = (
                b"\x89PNG\r\n\x1a\n"
                + struct.pack(">I", 13)
                + b"IHDR"
                + struct.pack(">II", 123 if tag == "alpha" else 124, 123 if tag == "alpha" else 124)
                + b"\x08\x02\x00\x00\x00"
                + b"\x00\x00\x00\x00"
            )
            artifact.write_bytes(payload)
            with record_lock:
                records[tag] = {
                    "worker_id": contracts[tag]["worker_id"],
                    "work": work,
                    "requested_prompt": "alpha prompt" if tag == "alpha" else "beta prompt",
                    "prompt": prompt,
                    "artifact": artifact,
                    "inputs": list(inputs_map[tag]),
                    "source_hash": self._source_hash(inputs_map[tag]),
                    "payload": payload,
                    "payload_hash": self._sha256_hex(payload),
                    "input_arg": cmd[cmd.index("--image") + 1],
                }
            return Result("generated image: %s\n" % artifact)

        mod.subprocess.run = fake_run
        try:
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                out_alpha = root / "alpha.png"
                out_beta = root / "beta.png"
                inputs_alpha = [root / "alpha-input.png"]
                inputs_beta = [root / "beta-input.png"]
                inputs_alpha[0].write_bytes(b"alpha input")
                inputs_beta[0].write_bytes(b"beta input")
                inputs_map = {
                    "alpha": inputs_alpha,
                    "beta": inputs_beta,
                }
                contracts.update(
                    {
                        "alpha": self._worker_contract("worker-alpha", "alpha prompt", inputs_alpha, out_alpha, "generated_alpha.png"),
                        "beta": self._worker_contract("worker-beta", "beta prompt", inputs_beta, out_beta, "generated_beta.png"),
                    }
                )

                results = {}
                errors = []

                def worker(name, prompt, out, inputs):
                    try:
                        rc = mod.run_codex(prompt, out, "1024x1024", inputs, 5, 1)
                        results[name] = {
                            "worker_id": contracts[name]["worker_id"],
                            "rc": rc,
                            "output": out,
                            "sidecar": out.with_suffix(out.suffix + ".provenance.json"),
                            "provenance": json.loads(out.with_suffix(out.suffix + ".provenance.json").read_text(encoding="utf-8")),
                        }
                    except BaseException as exc:
                        errors.append(exc)

                threads = [
                    threading.Thread(target=worker, args=("alpha", "alpha prompt", out_alpha, inputs_alpha)),
                    threading.Thread(target=worker, args=("beta", "beta prompt", out_beta, inputs_beta)),
                ]
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join()

                self.assertEqual([], errors)
                self.assertEqual(2, len(results))
                self.assertEqual(2, len(records))

                alpha = results["alpha"]
                beta = results["beta"]
                alpha_prov = alpha["provenance"]
                beta_prov = beta["provenance"]
                alpha_record = records["alpha"]
                beta_record = records["beta"]

                self.assertEqual(0, alpha["rc"])
                self.assertEqual(0, beta["rc"])
                self.assertNotEqual(alpha_record["prompt"], beta_record["prompt"])
                self.assertNotEqual(alpha_record["input_arg"], beta_record["input_arg"])
                self.assertNotEqual(alpha_record["work"], beta_record["work"])
                self.assertNotEqual(alpha_record["artifact"], beta_record["artifact"])
                self.assertNotEqual(alpha_prov["session_id"], beta_prov["session_id"])
                self.assertNotEqual(alpha_prov["workdir"], beta_prov["workdir"])
                self.assertNotEqual(alpha_prov["generated_artifact"], beta_prov["generated_artifact"])
                self.assertNotEqual(alpha_prov["output_path"], beta_prov["output_path"])
                self.assertNotEqual(alpha["sidecar"], beta["sidecar"])
                self.assertEqual(alpha_record["payload"], alpha["output"].read_bytes())
                self.assertEqual(beta_record["payload"], beta["output"].read_bytes())
                self.assertNotEqual(alpha["output"].read_bytes(), beta["output"].read_bytes())
                self.assertEqual(alpha_prov["model_context"]["input_count"], 1)
                self.assertEqual(beta_prov["model_context"]["input_count"], 1)

                seen_sessions = set()
                seen_workdirs = set()
                self._assert_worker_ownership(contracts["alpha"], alpha, alpha_record, seen_sessions, seen_workdirs)
                self._assert_worker_ownership(contracts["beta"], beta, beta_record, seen_sessions, seen_workdirs)

                with self.subTest("swap-entire-results"):
                    with self.assertRaises(AssertionError):
                        self._assert_worker_ownership(contracts["alpha"], beta, beta_record, set(), set())
                    with self.assertRaises(AssertionError):
                        self._assert_worker_ownership(contracts["beta"], alpha, alpha_record, set(), set())

                tampered_alpha = {
                    **alpha,
                    "provenance": {
                        **alpha_prov,
                        "generated_artifact": beta_prov["generated_artifact"],
                        "generated_hash": beta_prov["generated_hash"],
                        "output_hash": beta_prov["output_hash"],
                    },
                }
                with self.subTest("substitute-b-generated-artifact-and-hash"):
                    with self.assertRaises(AssertionError):
                        self._assert_worker_ownership(contracts["alpha"], tampered_alpha, alpha_record, set(), set())
        finally:
            mod.subprocess.run = original_run


if __name__ == "__main__":
    unittest.main()
