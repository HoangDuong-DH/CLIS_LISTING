import importlib.util
import json
import os
import struct
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
VALID_POLICY_HASH_A = "a" * 64
VALID_POLICY_HASH_B = "b" * 64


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


def write_pack(path, policy_hash=None, include_art_meta=False):
    pack = {
        "listing": "L1",
        "blocks": [
            {
                "id": "01",
                "aspect": "1:1",
                "prompt": "prompt",
                "source_images": [{"file": "a.png"}],
            }
        ],
    }
    if include_art_meta:
        pack["art_direction_meta"] = {}
        if policy_hash is not None:
            pack["art_direction_meta"]["policy_hash"] = policy_hash
            pack["art_direction_meta"]["policy_version"] = "1.1.0"
            pack["art_direction_meta"]["rule_ids"] = ["rule-1"]
            pack["art_direction_meta"]["technique_ids"] = ["tech-1"]
    path.write_text(json.dumps(pack), encoding="utf-8")


def write_backend(path, body='return "full prompt"'):
    path.write_text(
        "def build_full_prompt(prompt, image_names, size, single_pass=True):\n"
        "    %s\n" % body,
        encoding="utf-8",
    )


def subprocess_completed(returncode, stdout="", stderr=""):
    return mock.Mock(returncode=returncode, stdout=stdout, stderr=stderr)


def render_task(root, out=None):
    out = out or (root / "out.png")
    return {
        "task_id": "L1_01_d1",
        "listing_id": "L1",
        "pack_path": str(root / "pack_render.json"),
        "prompt": "prompt",
        "prompt_hash": "ph",
        "source_hash": "sh",
        "source_order": ["a.png"],
        "files": [str(root / "a.png")],
        "missing": [],
        "size": "1024x1024",
        "output_path": str(out),
        "policy_hash": "policy",
        "identity": {
            "prompt_hash": "ph",
            "prompt_bytes_hash": "ph",
            "source_hash": "sh",
            "source_order": ["a.png"],
            "requested_size": "1024x1024",
            "pack_hash": "pack",
            "policy_hash": "policy",
            "backend_hash": "backend",
            "template_hash": "template",
            "model_id": "model",
            "task_identity_hash": "identity",
        },
    }


def run_one_for_test(mod, task, man, report, retries=1, sleep=True):
    kwargs = {
        "retries": retries,
        "gov": mod.Governor(1, 1, 1),
        "man": man,
        "backoffs": [0],
        "timeout_sec": 5,
        "backend_timeout_sec": 4,
        "backend_retries": 1,
        "single_pass": True,
        "run_report": report,
    }
    if sleep:
        return mod.run_one(task, "backend.py", "--input", **kwargs)
    with mock.patch.object(mod.time, "sleep"):
        return mod.run_one(task, "backend.py", "--input", **kwargs)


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

    def test_art_direction_policy_hash_is_extracted_and_invalidates_identity(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw = root / "raw"
            out = root / "out"
            raw.mkdir()
            out.mkdir()
            (raw / "a.png").write_bytes(b"raw")
            pack = root / "pack_render_art.json"
            write_pack(pack, policy_hash=VALID_POLICY_HASH_A, include_art_meta=True)

            first = mod.tasks_from_pack(str(pack), str(raw), str(out))[0]
            first_identity = mod.build_task_identity(first, "same-pack", "backend", "template", "model")

            write_pack(pack, policy_hash=VALID_POLICY_HASH_B, include_art_meta=True)
            second = mod.tasks_from_pack(str(pack), str(raw), str(out))[0]
            second_identity = mod.build_task_identity(second, "same-pack", "backend", "template", "model")

            self.assertEqual(VALID_POLICY_HASH_A, first["policy_hash"])
            self.assertEqual(VALID_POLICY_HASH_B, second["policy_hash"])
            self.assertNotEqual(first_identity["task_identity_hash"], second_identity["task_identity_hash"])

    def test_art_direction_meta_without_policy_fields_uses_none_when_no_learned_effects(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw = root / "raw"
            out = root / "out"
            raw.mkdir()
            out.mkdir()
            (raw / "a.png").write_bytes(b"raw")
            pack = root / "pack_render_art.json"

            write_pack(pack, include_art_meta=True)
            task = mod.tasks_from_pack(str(pack), str(raw), str(out))[0]

            self.assertEqual("none", task["policy_hash"])

    def test_art_direction_meta_partial_or_invalid_policy_fails_closed(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw = root / "raw"
            out = root / "out"
            raw.mkdir()
            out.mkdir()
            (raw / "a.png").write_bytes(b"raw")
            pack = root / "pack_render_art.json"

            write_pack(pack, policy_hash="not-a-64-hex-policy", include_art_meta=True)
            with self.assertRaises(RuntimeError):
                mod.tasks_from_pack(str(pack), str(raw), str(out))

            data = json.loads(pack.read_text(encoding="utf-8"))
            data["art_direction_meta"] = {
                "policy_hash": None,
                "policy_version": None,
                "rule_ids": ["rule-1"],
                "technique_ids": [],
            }
            pack.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(RuntimeError):
                mod.tasks_from_pack(str(pack), str(raw), str(out))

    def test_art_direction_learned_effects_without_policy_fails_closed(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw = root / "raw"
            out = root / "out"
            raw.mkdir()
            out.mkdir()
            (raw / "a.png").write_bytes(b"raw")
            pack = root / "pack_render_art.json"
            write_pack(pack, include_art_meta=True)
            data = json.loads(pack.read_text(encoding="utf-8"))
            data["blocks"][0]["art_direction"] = {
                "learned_effects": {"prop_density": {"value": "low", "ratio": 0.2}}
            }
            pack.write_text(json.dumps(data), encoding="utf-8")

            with self.assertRaises(RuntimeError):
                mod.tasks_from_pack(str(pack), str(raw), str(out))

    def test_unresolved_pack_without_art_direction_meta_uses_explicit_none_policy(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw = root / "raw"
            out = root / "out"
            raw.mkdir()
            out.mkdir()
            (raw / "a.png").write_bytes(b"raw")
            pack = root / "pack_render.json"
            write_pack(pack)

            task = mod.tasks_from_pack(str(pack), str(raw), str(out))[0]

            self.assertEqual("none", task["policy_hash"])

    def test_tasks_from_pack_rejects_reserved_qc_keys_even_if_lint_is_bypassed(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw = root / "raw"
            out = root / "out"
            raw.mkdir()
            out.mkdir()
            (raw / "a.png").write_bytes(b"raw")
            pack = root / "pack_render.json"
            write_pack(pack)

            data = json.loads(pack.read_text(encoding="utf-8"))
            data["qc_report"] = {"verdict": "PASS"}
            pack.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(RuntimeError):
                mod.tasks_from_pack(str(pack), str(raw), str(out))

            data.pop("qc_report")
            data["blocks"][0]["selected_remedy"] = {"remedy_id": "PASS"}
            pack.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(RuntimeError):
                mod.tasks_from_pack(str(pack), str(raw), str(out))

            data["blocks"][0].pop("selected_remedy")
            data["blocks"][0]["art_direction"] = {"qc_focus": ["allowed"]}
            pack.write_text(json.dumps(data), encoding="utf-8")
            tasks = mod.tasks_from_pack(str(pack), str(raw), str(out))
            self.assertEqual(1, len(tasks))

    def test_actual_current_legacy_art_pack_uses_none_policy_when_present(self):
        mod = load_render_farm()
        pack = ROOT / "listings" / "47001955216" / "pack" / "pack_render_art.json"
        raw = ROOT / "listings" / "47001955216" / "raw"
        if not pack.is_file() or not raw.is_dir():
            self.skipTest("current listing 47001955216 pack/raw not present")

        tasks = mod.tasks_from_pack(str(pack), str(raw), str(pack.parent / "out-test"))

        self.assertGreater(len(tasks), 0)
        self.assertEqual({"none"}, {task["policy_hash"] for task in tasks})

    def test_template_hash_for_python_backend_tracks_build_full_prompt_body(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            first = Path(td) / "backend_a.py"
            second = Path(td) / "backend_b.py"
            write_backend(first, 'return "one"')
            write_backend(second, 'return "two"')

            self.assertNotEqual(mod.template_hash_for_backend(first), mod.template_hash_for_backend(second))

    def test_template_hash_for_python_backend_missing_build_full_prompt_fails_closed(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            backend = Path(td) / "backend.py"
            backend.write_text("def other():\n    return 'x'\n", encoding="utf-8")

            with self.assertRaises(RuntimeError):
                mod.template_hash_for_backend(backend)

    def test_dry_run_binds_non_none_template_hash_into_manifest_identity(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw = root / "raw"
            out = root / "out"
            raw.mkdir()
            out.mkdir()
            (raw / "a.png").write_bytes(b"raw")
            pack = root / "pack_render.json"
            manifest = root / "manifest.json"
            backend = root / "backend.py"
            write_pack(pack)
            write_backend(backend)

            argv = [
                "render_farm.py",
                "--pack",
                str(pack),
                "--src",
                str(raw),
                "--out",
                str(out),
                "--backend-script",
                str(backend),
                "--manifest",
                str(manifest),
                "--dry-run",
            ]
            with mock.patch.object(sys, "argv", argv):
                mod.main()

            data = json.loads(manifest.read_text(encoding="utf-8"))
            rec = next(iter(data["tasks"].values()))
            self.assertNotEqual("none", rec["identity"]["template_hash"])

    def test_high_risk_blocks_schedule_before_simple_product_only(self):
        mod = load_render_farm()
        simple_task = {
            "task_id": "L1_09_d1",
            "section": "sanpham",
            "block": "09",
            "risk_level": "low",
            "people_present": False,
            "source_count": 1,
            "text_mode": "none",
        }
        people_task = {
            "task_id": "L1_01_d1",
            "section": "key",
            "block": "01",
            "risk_level": "high",
            "people_present": True,
            "source_count": 1,
            "text_mode": "overlay",
        }
        combo_task = {
            "task_id": "L1_02_d1",
            "section": "key",
            "block": "02",
            "risk_level": "high",
            "people_present": False,
            "source_count": 3,
            "text_mode": "none",
        }

        ordered = sorted([simple_task, people_task, combo_task], key=mod.task_priority)

        self.assertEqual(
            [people_task["task_id"], combo_task["task_id"]],
            [task["task_id"] for task in ordered[:2]],
        )

    def test_task_priority_does_not_mutate_generation_contract_fields(self):
        mod = load_render_farm()
        task = {
            "task_id": "L1_01_d1",
            "block": "01",
            "risk_level": "high",
            "people_present": True,
            "source_count": 2,
            "text_mode": "overlay",
            "model": "gpt-image-2",
            "size": "1024x1536",
            "quality": "high",
            "prompt": "original prompt",
        }
        before = dict(task)

        mod.task_priority(task)

        self.assertEqual(before, task)

    def test_task_priority_ignores_prompt_title_negative_and_claim_prose(self):
        mod = load_render_farm()
        base = {
            "task_id": "L1_05_d1",
            "section": "detail",
            "block": "05",
            "risk_level": "low",
            "people_present": False,
            "source_count": 1,
            "text_zones": [],
        }
        noisy = {
            **base,
            "prompt": "contains claim compliance risk high hold words",
            "title": "critical risk headline",
            "negative": "avoid compliance issue",
            "claims": ["high risk prose"],
        }

        self.assertEqual(mod.task_priority(base), mod.task_priority(noisy))

    def test_task_priority_invalid_risk_enum_is_not_high(self):
        mod = load_render_farm()
        invalid = {
            "task_id": "L1_01_d1",
            "section": "key",
            "block": "01",
            "risk_level": "high-ish risk prose",
            "people_present": False,
            "source_count": 1,
            "text_zones": [],
        }
        high = {
            **invalid,
            "task_id": "L1_02_d1",
            "block": "02",
            "risk_level": "high",
        }

        self.assertLess(mod.task_priority(high), mod.task_priority(invalid))

    def test_task_priority_uses_structured_text_zones_not_text_prose(self):
        mod = load_render_farm()
        no_overlay = {
            "task_id": "L1_01_d1",
            "section": "key",
            "block": "01",
            "risk_level": "medium",
            "people_present": False,
            "source_count": 1,
            "text": "overlay words in prose must not count",
            "text_zones": [],
        }
        overlay = {
            **no_overlay,
            "task_id": "L1_02_d1",
            "block": "02",
            "text": "",
            "text_zones": [{"id": "headline"}],
        }

        self.assertLess(mod.task_priority(overlay), mod.task_priority(no_overlay))

    def test_tasks_from_pack_carries_structured_priority_fields(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw = root / "raw"
            out = root / "out"
            raw.mkdir()
            out.mkdir()
            (raw / "a.png").write_bytes(b"raw-a")
            (raw / "b.png").write_bytes(b"raw-b")
            pack = root / "pack_render.json"
            pack.write_text(
                json.dumps(
                    {
                        "listing": "L1",
                        "blocks": [
                            {
                                "id": "01",
                                "section": "key",
                                "risk_level": "high",
                                "people_present": True,
                                "text_mode": "overlay",
                                "source_images": [{"file": "a.png"}, {"file": "b.png"}],
                                "prompt": "prompt",
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )

            task = mod.tasks_from_pack(str(pack), str(raw), str(out))[0]

            self.assertEqual("key", task["section"])
            self.assertEqual("high", task["risk_level"])
            self.assertIs(task["people_present"], True)
            self.assertEqual("overlay", task["text_mode"])
            self.assertEqual(2, task["source_count"])

    def test_build_backend_cmd_uses_resolved_bash_for_legacy_shell_backend_on_windows_paths(self):
        mod = load_render_farm()
        task = {
            "prompt": "prompt",
            "output_path": r"D:\listing out\out.png",
            "size": "1024x1024",
            "files": [r"D:\listing raw\a.png"],
        }

        cmd = mod.build_backend_cmd(task, r"D:\tools\legacy-wrapper", "--input", bash_path=r"C:\Program Files\Git\bin\bash.exe")

        self.assertEqual(r"C:\Program Files\Git\bin\bash.exe", cmd[0])
        self.assertEqual("/d/tools/legacy-wrapper", cmd[1])
        self.assertEqual("/d/listing out/out.png", cmd[3])
        self.assertIn("/d/listing raw/a.png", cmd)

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

    def test_effective_codex_kmax_requires_explicit_parallel_opt_in(self):
        mod = load_render_farm()

        self.assertEqual(1, mod.effective_codex_kmax(8))
        self.assertEqual(1, mod.effective_codex_kmax(8, allow_parallel_codex=False))
        self.assertEqual(8, mod.effective_codex_kmax(8, allow_parallel_codex=True))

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

    def test_run_report_preserves_all_attempts(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "run_report.json"
            task = {
                "task_id": "L1_01_d1",
                "prompt": "prompt",
                "prompt_hash": "ph",
                "source_hash": "sh",
                "source_order": ["a.png"],
                "size": "1024x1024",
                "output_path": str(Path(td) / "out.png"),
                "identity": {
                    "task_identity_hash": "identity",
                    "pack_hash": "pack",
                    "policy_hash": "policy",
                    "backend_hash": "backend",
                    "template_hash": "template",
                    "model_id": "model",
                },
            }
            report = mod.RunReport(path, {"run_id": "r1"})

            a1 = report.start_attempt(task, 1, "worker-1")
            report.finish_attempt(a1, {"status": "failed", "error": "timeout"})
            a2 = report.start_attempt(task, 2, "worker-1")
            report.finish_attempt(a2, {"status": "done", "output_hash": "abc"})

            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(["failed", "done"], [a["status"] for a in data["attempts"]])
            self.assertEqual("r1", data["run"]["run_id"])
            self.assertEqual(["1", "2"], [a["attempt_id"].rsplit("-", 1)[-1] for a in data["attempts"]])
            self.assertIn("duration_sec", data["attempts"][0])

    def test_run_one_records_failed_retry_and_done_attempts_in_report(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            task = render_task(root)
            man = mod.Manifest(str(root / "manifest.json"))
            report = mod.RunReport(root / "render_runs" / "r1" / "run_report.json", {"run_id": "r1"})
            calls = []

            def fake_run(cmd, capture_output, text, timeout):
                calls.append(cmd)
                if len(calls) == 2:
                    Path(cmd[3]).write_bytes(png_bytes(1024, 1024))
                    return subprocess_completed(returncode=0)
                return subprocess_completed(returncode=1, stderr="backend failed")

            with mock.patch.object(mod.subprocess, "run", side_effect=fake_run), mock.patch.object(mod.time, "sleep"):
                status = mod.run_one(
                    task,
                    str(root / "backend.py"),
                    "--input",
                    retries=2,
                    gov=mod.Governor(1, 1, 1),
                    man=man,
                    backoffs=[0],
                    timeout_sec=5,
                    backend_timeout_sec=4,
                    backend_retries=1,
                    single_pass=True,
                    run_report=report,
                )

            self.assertEqual("done", status)
            manifest_rec = man.get("L1_01_d1")
            data = json.loads((root / "render_runs" / "r1" / "run_report.json").read_text(encoding="utf-8"))
            self.assertEqual(["failed", "done"], [a["status"] for a in data["attempts"]])
            self.assertEqual(manifest_rec["output_hash"], data["attempts"][-1]["output_hash"])
            self.assertEqual(manifest_rec["status"], data["attempts"][-1]["status"])

    def test_subprocess_runtime_error_records_failed_attempt_and_manifest_without_reraising(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            task = render_task(root)
            man = mod.Manifest(str(root / "manifest.json"))
            report_path = root / "render_runs" / "r1" / "run_report.json"
            report = mod.RunReport(report_path, {"run_id": "r1"})

            with mock.patch.object(mod.subprocess, "run", side_effect=RuntimeError("backend exploded")):
                status = run_one_for_test(mod, task, man, report, retries=1, sleep=False)

            data = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertIs(status, False)
            self.assertEqual(["failed"], [a["status"] for a in data["attempts"]])
            self.assertNotEqual("running", data["attempts"][0]["status"])
            self.assertIn("backend exploded", data["attempts"][0]["error"])
            self.assertEqual("failed", man.get("L1_01_d1")["status"])
            self.assertEqual(1, len(data["attempts"]))

    def test_output_hash_postprocess_failure_is_terminalized_then_retried(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            task = render_task(root)
            man = mod.Manifest(str(root / "manifest.json"))
            report_path = root / "render_runs" / "r1" / "run_report.json"
            report = mod.RunReport(report_path, {"run_id": "r1"})
            real_file_sha12 = mod.file_sha12
            hash_calls = {"output": 0}

            def fake_run(cmd, capture_output, text, timeout):
                Path(cmd[3]).write_bytes(png_bytes(1024, 1024))
                return subprocess_completed(returncode=0)

            def flaky_hash(path):
                if Path(path) == Path(task["output_path"]):
                    hash_calls["output"] += 1
                    if hash_calls["output"] == 1:
                        raise RuntimeError("hash failed once")
                return real_file_sha12(path)

            with mock.patch.object(mod.subprocess, "run", side_effect=fake_run), mock.patch.object(mod, "file_sha12", side_effect=flaky_hash), mock.patch.object(mod.time, "sleep"):
                status = run_one_for_test(mod, task, man, report, retries=2)

            data = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual("done", status)
            self.assertEqual(["failed", "done"], [a["status"] for a in data["attempts"]])
            self.assertIn("hash failed once", data["attempts"][0]["error"])
            self.assertEqual("done", man.get("L1_01_d1")["status"])
            self.assertEqual(man.get("L1_01_d1")["output_hash"], data["attempts"][-1]["output_hash"])

    def test_transient_manifest_terminal_write_failure_recovers_without_duplicate_finish(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            task = render_task(root)
            man = mod.Manifest(str(root / "manifest.json"))
            report_path = root / "render_runs" / "r1" / "run_report.json"
            report = mod.RunReport(report_path, {"run_id": "r1"})
            real_write = man._write
            writes = {"count": 0}

            def fake_run(cmd, capture_output, text, timeout):
                Path(cmd[3]).write_bytes(png_bytes(1024, 1024))
                return subprocess_completed(returncode=0)

            def flaky_write():
                writes["count"] += 1
                if writes["count"] == 2:
                    raise OSError("transient manifest write")
                return real_write()

            with mock.patch.object(mod.subprocess, "run", side_effect=fake_run), mock.patch.object(man, "_write", side_effect=flaky_write):
                status = run_one_for_test(mod, task, man, report, retries=1)

            data = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual("done", status)
            self.assertEqual(["done"], [a["status"] for a in data["attempts"]])
            self.assertEqual(1, len(data["attempts"]))
            self.assertEqual("done", json.loads((root / "manifest.json").read_text(encoding="utf-8"))["tasks"]["L1_01_d1"]["status"])

    def test_permanent_manifest_terminal_write_failure_raises_after_report_terminal(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            task = render_task(root)
            man = mod.Manifest(str(root / "manifest.json"))
            report_path = root / "render_runs" / "r1" / "run_report.json"
            report = mod.RunReport(report_path, {"run_id": "r1"})

            def fake_run(cmd, capture_output, text, timeout):
                Path(cmd[3]).write_bytes(png_bytes(1024, 1024))
                return subprocess_completed(returncode=0)

            with mock.patch.object(mod.subprocess, "run", side_effect=fake_run), mock.patch.object(man, "_write", side_effect=OSError("disk stuck")):
                with self.assertRaisesRegex(RuntimeError, "manifest terminal write failed"):
                    run_one_for_test(mod, task, man, report, retries=1)

            data = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(["failed"], [a["status"] for a in data["attempts"]])
            self.assertNotEqual("running", data["attempts"][0]["status"])
            self.assertIn("disk stuck", data["attempts"][0]["error"])

    def test_keyboard_interrupt_terminalizes_report_and_manifest_then_reraises_original(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            task = render_task(root)
            man = mod.Manifest(str(root / "manifest.json"))
            report_path = root / "render_runs" / "r1" / "run_report.json"
            report = mod.RunReport(report_path, {"run_id": "r1"})

            with mock.patch.object(mod.subprocess, "run", side_effect=KeyboardInterrupt()):
                with self.assertRaises(KeyboardInterrupt):
                    run_one_for_test(mod, task, man, report, retries=1)

            report_data = json.loads(report_path.read_text(encoding="utf-8"))
            manifest_data = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(1, len(report_data["attempts"]))
            self.assertEqual("failed", report_data["attempts"][0]["status"])
            self.assertIn("KeyboardInterrupt", report_data["attempts"][0]["error"])
            self.assertEqual("failed", manifest_data["tasks"]["L1_01_d1"]["status"])
            self.assertIn("KeyboardInterrupt", manifest_data["tasks"]["L1_01_d1"]["error"])

    def test_keyboard_interrupt_transient_manifest_failure_retries_then_reraises_original(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            task = render_task(root)
            man = mod.Manifest(str(root / "manifest.json"))
            report_path = root / "render_runs" / "r1" / "run_report.json"
            report = mod.RunReport(report_path, {"run_id": "r1"})
            real_write = man._write
            writes = {"count": 0}

            def flaky_write():
                writes["count"] += 1
                if writes["count"] == 2:
                    raise OSError("transient interrupt manifest write")
                return real_write()

            with mock.patch.object(mod.subprocess, "run", side_effect=KeyboardInterrupt()), mock.patch.object(man, "_write", side_effect=flaky_write):
                with self.assertRaises(KeyboardInterrupt):
                    run_one_for_test(mod, task, man, report, retries=1)

            report_data = json.loads(report_path.read_text(encoding="utf-8"))
            manifest_data = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(1, len(report_data["attempts"]))
            self.assertEqual("failed", report_data["attempts"][0]["status"])
            self.assertEqual("failed", manifest_data["tasks"]["L1_01_d1"]["status"])
            self.assertGreaterEqual(writes["count"], 3)

    def test_keyboard_interrupt_permanent_manifest_failure_raises_runtime_error_chained_from_original(self):
        mod = load_render_farm()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            task = render_task(root)
            man = mod.Manifest(str(root / "manifest.json"))
            report_path = root / "render_runs" / "r1" / "run_report.json"
            report = mod.RunReport(report_path, {"run_id": "r1"})
            real_write = man._write
            writes = {"count": 0}

            def broken_terminal_write():
                writes["count"] += 1
                if writes["count"] >= 2:
                    raise OSError("permanent interrupt manifest write")
                return real_write()

            with mock.patch.object(mod.subprocess, "run", side_effect=KeyboardInterrupt()), mock.patch.object(man, "_write", side_effect=broken_terminal_write):
                with self.assertRaisesRegex(RuntimeError, "manifest terminal write failed") as cm:
                    run_one_for_test(mod, task, man, report, retries=1)

            report_data = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertIsInstance(cm.exception.__cause__, KeyboardInterrupt)
            self.assertEqual(1, len(report_data["attempts"]))
            self.assertEqual("failed", report_data["attempts"][0]["status"])
            self.assertIn("KeyboardInterrupt", report_data["attempts"][0]["error"])
            self.assertIn("manifest terminal write failed", report_data["attempts"][0].get("manifest_error", ""))


if __name__ == "__main__":
    unittest.main()
