# -*- coding: utf-8 -*-
"""Codex image backend: attach product raws with `codex exec --image`."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


CAP_RE = ("at capacity", "rate limit", "rate-limit", "overloaded", "try again", "temporarily", "timed out", "429")
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
# Filesystems can expose coarse mtimes. Allow a small documented skew while still rejecting old artifacts.
FS_MTIME_TOLERANCE_NS = 2_000_000_000
GENERATED_IMAGE_PATH_RE = re.compile(
    r"(?P<quote>[\"'`])(?P<qpath>(?:[A-Za-z]:[\\/]|/)[^\r\n\"'`<>|]*?generated_images[\\/][^\r\n\"'`<>|]*?\.png)(?P=quote)"
    r"|(?P<upath>(?:[A-Za-z]:[\\/]|/)[^\r\n\"'`<>|]*?generated_images[\\/][^\r\n\"'`<>|]*?\.png)(?=$|[\s,;\]\)])",
    re.IGNORECASE,
)


def build_full_prompt(prompt, image_names, size, single_pass=True):
    ref_line = ""
    if image_names:
        ref_line = "\nREFERENCE PRODUCT IMAGES are attached to this prompt: " + ", ".join(image_names)
    size_line = "\nSIZE: %s" % size if size else ""
    single_pass_block = ""
    if single_pass:
        single_pass_block = """
SINGLE-PASS EXECUTION CONTRACT:
- Make EXACTLY ONE image_gen call; exactly one image_gen tool invocation is allowed.
- Do not critique the result.
- Do not compare alternatives.
- Do not regenerate.
- Do not run OCR, visual QC, self-review, targeted refinement, or a second image pass.
- Do not scan, list, search, or copy from any global generated_images directory.
- Do not choose "latest" files. Do not copy any artifact to out.png.
- Backend provenance parser chooses the exact generated artifact from this Codex process output.
- After the one image_gen call completes, stop without model narration.
"""
    return """You are producing a premium Shopee e-commerce product image with native image generation.%s

PROMPT: %s%s

HARD REQUIREMENTS:
- Use your built-in image_gen tool in NATIVE image-edit mode with the attached reference product image(s) as input images. Render the ENTIRE final image (product + background scene + all text overlay) in ONE native image_gen pass.
- Follow the SINGLE-PASS EXECUTION CONTRACT when present.
- PRODUCT PROMINENCE: the product is the bold, dominant hero and MUST genuinely occupy the frame proportion stated in PROMPT.
- DO NOT composite, paste or overlay with code. Let image_gen itself produce the whole cohesive image.
- Keep the product from the reference image(s) faithful: same bottle/box shape, cap/lid colour, product colour, label layout, brand and wording.
- Render every quoted Vietnamese overlay string EXACTLY, character-for-character, preserving all diacritics.
- Let image_gen produce the final PNG artifact; do not copy it yourself.%s""" % (ref_line, prompt, size_line, single_pass_block)


def file_sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _atomic_copy(src, dst):
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(prefix=dst.name + ".", suffix=".tmp", dir=str(dst.parent), delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        shutil.copyfile(src, tmp_path)
        os.replace(tmp_path, dst)
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


def _atomic_write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    with tempfile.NamedTemporaryFile("w", prefix=path.name + ".", suffix=".tmp", dir=str(path.parent), delete=False, encoding="utf-8", newline="\n") as tmp:
        tmp.write(payload)
        tmp_path = Path(tmp.name)
    try:
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


def _path_identity(path):
    return os.path.normcase(str(Path(path).resolve(strict=False)))


def extract_generated_artifacts(output):
    artifacts = []
    seen = set()
    for match in GENERATED_IMAGE_PATH_RE.finditer(output or ""):
        raw = match.group("qpath") or match.group("upath")
        if raw not in seen:
            seen.add(raw)
            artifacts.append(Path(raw))
    return artifacts


def _is_valid_png(path):
    try:
        with Path(path).open("rb") as fh:
            return fh.read(len(PNG_SIGNATURE)) == PNG_SIGNATURE
    except OSError:
        return False


def _is_inside_generated_images(path):
    return any(part.lower() == "generated_images" for part in Path(path).parts)


def _declared_generated_root(path):
    parts = Path(path).parts
    for index, part in enumerate(parts):
        if part.lower() == "generated_images":
            return Path(*parts[: index + 1])
    raise RuntimeError("generated artifact path does not declare generated_images root: %s" % path)


def _is_supported_absolute_path(path):
    text = str(path)
    if text.startswith("\\\\") or text.startswith("//"):
        return False
    return Path(path).is_absolute()


def select_session_artifact(output, run_started_ns):
    artifacts = []
    seen = set()
    raw_artifacts = extract_generated_artifacts(output)
    if not raw_artifacts and "generated_images" in (output or "").lower() and ".png" in (output or "").lower():
        raise RuntimeError("generated artifact is not a supported local absolute path")

    for artifact in raw_artifacts:
        if not _is_supported_absolute_path(artifact):
            raise RuntimeError("generated artifact is not a supported local absolute path: %s" % artifact)
        declared_root = _declared_generated_root(artifact).expanduser().resolve(strict=False)
        source = artifact.expanduser().resolve(strict=False)
        try:
            source.relative_to(declared_root)
        except ValueError:
            raise RuntimeError("resolved generated artifact escaped declared generated_images root: %s" % source)
        identity = _path_identity(source)
        if identity not in seen:
            seen.add(identity)
            artifacts.append(source)

    if len(artifacts) != 1:
        raise RuntimeError("expected exactly one generated artifact from this Codex session, found %d" % len(artifacts))

    source = artifacts[0]
    if not _is_inside_generated_images(source):
        raise RuntimeError("resolved generated artifact is outside generated_images: %s" % source)
    if not source.is_file():
        raise RuntimeError("generated artifact does not exist: %s" % source)
    if source.suffix.lower() != ".png" or not _is_valid_png(source):
        raise RuntimeError("generated artifact is not a valid PNG: %s" % source)

    mtime_ns = source.stat().st_mtime_ns
    if mtime_ns + FS_MTIME_TOLERANCE_NS < run_started_ns:
        raise RuntimeError("generated artifact is older than session start: %s" % source)
    return source


def _prepare_output_pair(source, out, provenance):
    out = Path(out)
    sidecar = out.with_suffix(out.suffix + ".provenance.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    output_tmp = None
    sidecar_tmp = None
    try:
        with tempfile.NamedTemporaryFile(prefix=out.name + ".", suffix=".tmp", dir=str(out.parent), delete=False) as tmp:
            output_tmp = Path(tmp.name)
        shutil.copyfile(source, output_tmp)
        provenance["output_hash"] = file_sha256(output_tmp)

        payload = json.dumps(provenance, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        with tempfile.NamedTemporaryFile("w", prefix=sidecar.name + ".", suffix=".tmp", dir=str(sidecar.parent), delete=False, encoding="utf-8", newline="\n") as tmp:
            tmp.write(payload)
            sidecar_tmp = Path(tmp.name)
        return output_tmp, sidecar_tmp
    except Exception:
        for tmp_path in (output_tmp, sidecar_tmp):
            if tmp_path and tmp_path.exists():
                tmp_path.unlink()
        raise


def _publish_output_pair(output_tmp, sidecar_tmp, out):
    out = Path(out)
    sidecar = out.with_suffix(out.suffix + ".provenance.json")
    published_sidecar = False
    try:
        os.replace(sidecar_tmp, sidecar)
        published_sidecar = True
        os.replace(output_tmp, out)
    except Exception:
        if published_sidecar:
            try:
                sidecar.unlink()
            except FileNotFoundError:
                pass
        try:
            if out.exists():
                out.unlink()
        except FileNotFoundError:
            pass
        raise
    finally:
        for tmp_path in (output_tmp, sidecar_tmp):
            if tmp_path.exists():
                tmp_path.unlink()


def _remove_unproven_outputs(out):
    out = Path(out)
    sidecar = out.with_suffix(out.suffix + ".provenance.json")
    for path in (out, sidecar):
        try:
            path.unlink()
        except FileNotFoundError:
            pass


def _copy_inputs(inputs, work):
    names, paths = [], []
    for i, ip in enumerate(inputs, 1):
        src = Path(ip)
        suffix = src.suffix if src.suffix else ".png"
        name = "prod%d%s" % (i, suffix.lower())
        dst = work / name
        shutil.copyfile(src, dst)
        names.append(name)
        paths.append(dst)
    return names, paths


def build_codex_cmd(work, image_paths, effort=None, sandbox="danger-full-access"):
    cmd = ["codex", "exec"]
    if effort:
        cmd += ["-c", 'model_reasoning_effort="%s"' % effort]
    cmd += ["--skip-git-repo-check", "-s", sandbox, "-C", str(work)]
    for image_path in image_paths:
        cmd += ["--image", str(image_path)]
    return cmd


def run_codex(prompt, out, size, inputs, timeout_sec, retries, keep_log=False, single_pass=True, sandbox="danger-full-access"):
    out = Path(out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    full_prompt_template_context = {
        "size": size,
        "single_pass": single_pass,
        "input_count": len(inputs),
        "effort": os.environ.get("GIMG_EFFORT"),
        "sandbox": sandbox,
    }

    last = ""
    for attempt in range(1, retries + 1):
        session_id = uuid.uuid4().hex
        with tempfile.TemporaryDirectory(prefix="gimg-comp.%s." % session_id) as td:
            work = Path(td)
            run_started_ns = time.time_ns()
            run_started_at = datetime.now(timezone.utc).isoformat()
            image_names, image_paths = _copy_inputs(inputs, work)
            full_prompt = build_full_prompt(prompt, image_names, size, single_pass=single_pass)
            log_path = work / "codex.log"
            cmd = build_codex_cmd(work, image_paths, effort=os.environ.get("GIMG_EFFORT"), sandbox=sandbox)

            try:
                result = subprocess.run(
                    cmd,
                    input=full_prompt,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout_sec,
                )
                last = (result.stdout or "") + (result.stderr or "")
            except subprocess.TimeoutExpired as exc:
                last = "codex exec timed out after %ss\n%s" % (timeout_sec, (exc.stderr or exc.stdout or ""))
                result = None
            except FileNotFoundError as exc:
                last = str(exc)
                result = None
            run_finished_ns = time.time_ns()
            run_finished_at = datetime.now(timezone.utc).isoformat()
            log_path.write_text(last, encoding="utf-8", errors="replace")

            try:
                if result is None or result.returncode != 0:
                    raise RuntimeError("codex exec failed")
                source = select_session_artifact(last, run_started_ns)
                provenance = {
                    "schema_version": "1.0.0",
                    "session_id": session_id,
                    "workdir": str(work),
                    "generated_artifact": str(source),
                    "generated_hash": file_sha256(source),
                    "output_path": str(out),
                    "run_started_at": run_started_at,
                    "run_finished_at": run_finished_at,
                    "run_started_ns": run_started_ns,
                    "run_finished_ns": run_finished_ns,
                    "model_context": full_prompt_template_context,
                }
                output_tmp, sidecar_tmp = _prepare_output_pair(source, out, provenance)
                _publish_output_pair(output_tmp, sidecar_tmp, out)
                if keep_log:
                    try:
                        _atomic_copy(log_path, out.with_suffix(".codex.log"))
                    except OSError as exc:
                        print("gpt_image_2_composite: keep_log failed after proven output pair: %s" % exc, file=sys.stderr)
                print(str(out))
                return 0
            except Exception as exc:
                _remove_unproven_outputs(out)
                last = "%s\n%s" % (last, exc)

            if attempt < retries:
                if any(k in last.lower() for k in CAP_RE):
                    wait = min(300, attempt * 20)
                    print("gpt_image_2_composite: transient attempt %d, backoff %ss" % (attempt, wait), file=sys.stderr)
                    time.sleep(wait)
                continue
            break
    print("gpt_image_2_composite: no proven session PNG. Last log:", file=sys.stderr)
    print("\n".join(last.splitlines()[-30:]), file=sys.stderr)
    return 1


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("prompt")
    ap.add_argument("out")
    ap.add_argument("--size", default="")
    ap.add_argument("--input", action="append", default=[])
    ap.add_argument("--timeout-sec", type=int, default=1200)
    ap.add_argument("--retries", type=int, default=1)
    ap.add_argument("--single-pass", dest="single_pass", action="store_true", default=True)
    ap.add_argument("--allow-self-review", dest="single_pass", action="store_false")
    ap.add_argument("--codex-sandbox", default="danger-full-access")
    args = ap.parse_args(argv)
    return run_codex(
        args.prompt,
        args.out,
        args.size,
        args.input,
        timeout_sec=args.timeout_sec,
        retries=args.retries,
        keep_log=bool(os.environ.get("GIMG_KEEPLOG")),
        single_pass=args.single_pass,
        sandbox=args.codex_sandbox,
    )


if __name__ == "__main__":
    sys.exit(main())
