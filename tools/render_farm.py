# -*- coding: utf-8 -*-
# render_farm.py v2 — PRODUCTION RENDER FACTORY (không phải chỉ parallel).
# pack contract -> task MANIFEST (status/hash/retry) -> RESUMABLE ADAPTIVE worker pool
# -> NATIVE composite backend DIRECT call. Đa-listing queue. dry-run (0 render).
#
# Tính năng (acceptance): manifest state · resume sau crash · skip done · KHÔNG overwrite
# ảnh done · re-render khi prompt_hash/source_hash đổi (vd thay ảnh raw) · adaptive K
# (probe K_START..K_MAX, backoff khi capacity) · retry/backoff · structured log · dry-run.
#
# DÙNG:
#   1 listing:  python tools/render_farm.py --listing-dir listings/47001955216 [--dry-run] [--kmax 4]
#   đa listing: python tools/render_farm.py --jobs jobs.json         (jobs.json = ["listings/A","listings/B"])
#   explicit:   python tools/render_farm.py --pack P --src S --out O [--blocks 01,05]
#
# Worker CƠ HỌC: chỉ đọc task đã compile -> gọi backend -> lưu ảnh. Không tự hiểu lại pack.
# reasoning_effort thấp CHỈ ở worker render (env GIMG_EFFORT), KHÔNG cho pack-builder/QC.
import argparse, ast, hashlib, json, os, re, shutil, struct, subprocess, sys, threading, time
from datetime import datetime, timezone
from pathlib import Path
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

SIZE_MAP = {"1:1": "1024x1024", "3:4": "1024x1536", "4:3": "1536x1024"}
CAP_RE = ("at capacity", "rate limit", "rate-limit", "overloaded", "try again", "temporarily", "timed out", "429")
DEFAULT_BACKEND = "tools/gpt_image_2_composite.py"
POLICY_HASH_RE = re.compile(r"^[0-9a-f]{64}$")
RESERVED_QC_KEYS = {"qc_report", "qc_findings", "ordered_reason_codes", "selected_remedy", "verdict"}


def effective_codex_kmax(kmax, allow_parallel_codex=False):
    if allow_parallel_codex:
        return max(1, int(kmax))
    return 1


def to_bash_path(p):
    """Windows path -> git-bash /drive/ để subprocess bash mở được (né lỗi space/backslash)."""
    p = os.path.abspath(p)
    m = re.match(r"^([A-Za-z]):[\\/]?(.*)$", p)
    if m:
        return "/" + m.group(1).lower() + "/" + m.group(2).replace("\\", "/")
    return p.replace("\\", "/")
_plock = threading.Lock()
def log(m):
    with _plock:
        print(m, flush=True)

def sha12(s):
    return hashlib.sha256(s.encode("utf-8") if isinstance(s, str) else s).hexdigest()[:12]

def file_sha12(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()[:12]

def _has_learned_effects(blocks):
    for block in blocks or []:
        if not isinstance(block, dict):
            continue
        art_direction = block.get("art_direction")
        if isinstance(art_direction, dict) and art_direction.get("learned_effects"):
            return True
    return False

def _raise_for_reserved_qc_keys(value, where):
    if not isinstance(value, dict):
        return
    found = sorted(set(value) & RESERVED_QC_KEYS)
    if found:
        raise RuntimeError("%s contains reserved QC keys: %s" % (where, ", ".join(found)))

def extract_policy_hash(pack_data, pack_path="<pack>"):
    if not isinstance(pack_data, dict) or "art_direction_meta" not in pack_data:
        if isinstance(pack_data, dict) and _has_learned_effects(pack_data.get("blocks")):
            raise RuntimeError("invalid art_direction policy provenance in %s: learned_effects without policy" % pack_path)
        return "none"
    meta = pack_data.get("art_direction_meta")
    if not isinstance(meta, dict):
        raise RuntimeError("invalid art_direction_meta in %s: expected object" % pack_path)
    blocks = pack_data.get("blocks") if isinstance(pack_data.get("blocks"), list) else []
    learned_effects = _has_learned_effects(blocks)
    policy_hash = meta.get("policy_hash")
    policy_version = meta.get("policy_version")
    rule_ids = meta.get("rule_ids")
    technique_ids = meta.get("technique_ids")
    fields_present = any(key in meta for key in ("policy_hash", "policy_version", "rule_ids", "technique_ids"))
    if not fields_present:
        if learned_effects:
            raise RuntimeError("invalid art_direction policy provenance in %s: learned_effects without policy" % pack_path)
        return "none"
    explicit_none = (
        "policy_hash" in meta and policy_hash is None
        and "policy_version" in meta and policy_version is None
        and "rule_ids" in meta and rule_ids == []
        and "technique_ids" in meta and technique_ids == []
    )
    if explicit_none:
        if learned_effects:
            raise RuntimeError("invalid art_direction policy provenance in %s: learned_effects without policy" % pack_path)
        return "none"
    if not isinstance(policy_hash, str) or not POLICY_HASH_RE.match(policy_hash):
        raise RuntimeError("invalid art_direction_meta.policy_hash in %s" % pack_path)
    if not isinstance(policy_version, str) or not policy_version.strip():
        raise RuntimeError("invalid art_direction_meta.policy_version in %s" % pack_path)
    for key, values in (("rule_ids", rule_ids), ("technique_ids", technique_ids)):
        if not isinstance(values, list) or any(not isinstance(item, str) or not item.strip() for item in values) or values != sorted(set(values)):
            raise RuntimeError("invalid art_direction_meta.%s in %s" % (key, pack_path))
    return policy_hash

def template_hash_for_backend(path):
    p = Path(path)
    if not str(p).lower().endswith(".py"):
        return file_sha12(p)
    try:
        source = p.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(p))
    except (OSError, SyntaxError) as e:
        raise RuntimeError("template hash failed for %s: %s" % (p, e))
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "build_full_prompt":
            segment = ast.get_source_segment(source, node)
            if not segment:
                raise RuntimeError("template hash failed for %s: cannot read build_full_prompt source" % p)
            return sha12(segment.encode("utf-8"))
    raise RuntimeError("template hash failed for %s: missing build_full_prompt" % p)

def resolve_bash_path():
    for env_name in ("RENDER_FARM_BASH", "GIT_BASH"):
        override = os.environ.get(env_name)
        if override and os.path.isfile(override):
            return override
    found = shutil.which("bash")
    if found:
        return found
    candidates = []
    for env_name in ("ProgramFiles", "ProgramFiles(x86)", "LocalAppData"):
        root = os.environ.get(env_name)
        if root:
            candidates += [
                os.path.join(root, "Git", "bin", "bash.exe"),
                os.path.join(root, "Git", "usr", "bin", "bash.exe"),
                os.path.join(root, "Programs", "Git", "bin", "bash.exe"),
            ]
    for candidate in candidates:
        if os.path.isfile(candidate):
            return candidate
    raise RuntimeError("legacy shell backend requires Git Bash/bash; set RENDER_FARM_BASH to bash.exe")

def ordered_source_hash(paths):
    digest = hashlib.sha256()
    for index, path in enumerate(paths):
        p = Path(path)
        try:
            raw = p.read_bytes()
        except OSError as e:
            raise RuntimeError("source hash failed for %s: %s" % (p, e))
        digest.update(str(index).encode("ascii"))
        digest.update(b"\0")
        digest.update(p.name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(hashlib.sha256(raw).digest())
    return digest.hexdigest()[:12]

def build_task_identity(task, pack_hash, backend_hash, template_hash, model_id):
    source_order = list(task.get("source_order") or [Path(f).name for f in task.get("files", [])])
    prompt = task.get("prompt")
    prompt_bytes_hash = sha12(prompt) if prompt is not None else task.get("prompt_hash", "none")
    identity = {
        "prompt_hash": task.get("prompt_hash", prompt_bytes_hash),
        "prompt_bytes_hash": prompt_bytes_hash,
        "source_hash": task.get("source_hash", "none"),
        "source_order": source_order,
        "requested_size": task.get("size") or task.get("requested_size"),
        "pack_hash": pack_hash,
        "policy_hash": task.get("policy_hash", "none"),
        "backend_hash": backend_hash,
        "template_hash": template_hash,
        "model_id": model_id,
    }
    canonical = json.dumps(identity, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    identity["task_identity_hash"] = hashlib.sha256(canonical).hexdigest()[:12]
    return identity

def bind_task_identities(tasks, backend_hash="unknown", template_hash="none", model_id="gpt-image-2"):
    pack_hashes = {}
    for task in tasks:
        pack = task.get("pack_path")
        if pack not in pack_hashes:
            pack_hashes[pack] = file_sha12(pack) if pack else "none"
        task["identity"] = build_task_identity(task, pack_hashes[pack], backend_hash, template_hash, model_id)
    return tasks

def resolve_backend_script(backend_script):
    backend = backend_script
    if not os.path.isfile(backend):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        cand = os.path.join(root, backend)
        if os.path.isfile(cand):
            backend = cand
    if not os.path.isfile(backend):
        raise RuntimeError("backend-script không tìm thấy: %s" % backend_script)
    try:
        backend_hash = file_sha12(backend)
    except OSError as e:
        raise RuntimeError("backend hash failed for %s: %s" % (backend, e))
    return backend, backend_hash

def parse_size(size):
    w, h = str(size).lower().replace(" ", "").split("x", 1)
    return int(w), int(h)

def validate_png(path, expected_size):
    path = Path(path)
    if not path.is_file():
        return False, "missing output PNG", None
    try:
        with path.open("rb") as f:
            sig = f.read(8)
            if sig != b"\x89PNG\r\n\x1a\n":
                return False, "not a PNG file", None
            length = struct.unpack(">I", f.read(4))[0]
            ctype = f.read(4)
            if ctype != b"IHDR" or length < 8:
                return False, "invalid PNG IHDR", None
            width, height = struct.unpack(">II", f.read(8))
    except Exception as e:
        return False, "cannot read PNG: %s" % e, None
    if width <= 0 or height <= 0:
        return False, "invalid PNG dimensions", None
    try:
        exp_w, exp_h = parse_size(expected_size)
        if width * exp_h != height * exp_w:
            return False, "PNG aspect %dx%d does not match requested %s" % (width, height, expected_size), (width, height)
    except Exception:
        return False, "invalid expected size: %s" % expected_size, (width, height)
    return True, "ok", (width, height)

def build_backend_cmd(task, backend, input_flag, backend_timeout_sec=None, backend_retries=1, single_pass=True, bash_path=None):
    backend_s = str(backend)
    if backend_s.lower().endswith(".py"):
        cmd = [sys.executable, backend_s, task["prompt"], task["output_path"], "--size", task["size"]]
        if backend_timeout_sec:
            cmd += ["--timeout-sec", str(backend_timeout_sec)]
        if backend_retries is not None:
            cmd += ["--retries", str(backend_retries)]
        cmd.append("--single-pass" if single_pass else "--allow-self-review")
    else:
        bash = bash_path or resolve_bash_path()
        cmd = [bash, to_bash_path(backend_s), task["prompt"], to_bash_path(task["output_path"]), "--size", task["size"]]
    for f in task["files"]:
        cmd += [input_flag, f if backend_s.lower().endswith(".py") else to_bash_path(f)]
    return cmd

def file_sig(path):
    try:
        st = os.stat(path); return "%d:%d" % (st.st_size, int(st.st_mtime))
    except OSError:
        return "MISSING"

def build_prompt(b, delta):
    parts = [b.get("prompt", "").strip()]
    if delta and delta != "none":
        parts.append("VARIANT DELTA: " + delta)
    neg = b.get("negative", "").strip()
    if neg:
        parts.append("NEGATIVE (do NOT include any of these): " + neg)
    return " ".join(p for p in parts if p)

def resolve_listing_dir(d):
    """listings/{id} -> (pack, src, out).

    Prefer art-resolved prompts when they are fresh. If pack_render.json was
    edited after pack_render_art.json, fall back to the source pack so stale
    art direction cannot silently drive a render.
    """
    pack_base = os.path.join(d, "pack", "pack_render.json")
    pack_art = os.path.join(d, "pack", "pack_render_art.json")
    pack = pack_base
    if os.path.isfile(pack_art) and (
        not os.path.isfile(pack_base) or os.path.getmtime(pack_art) >= os.path.getmtime(pack_base)
    ):
        pack = pack_art
    if not os.path.isfile(pack):
        pack = os.path.join(d, "pack", "pack.json")
    return pack, os.path.join(d, "raw"), os.path.join(d, "out")

def _priority_risk_value(value):
    if isinstance(value, dict):
        value = value.get("risk_level")
    text = str(value or "").strip().casefold()
    if text == "critical":
        return 0
    if text == "high":
        return 1
    if text == "medium":
        return 2
    if text == "low":
        return 3
    return 3

def _priority_bool(task, *keys):
    for key in keys:
        if key in task:
            value = task.get(key)
            return value is True
    return False

def _priority_source_count(task):
    for key in ("source_count", "source_image_count", "input_count"):
        if key in task:
            try:
                return int(task.get(key) or 0)
            except (TypeError, ValueError):
                return 0
    return len(task.get("source_order") or task.get("files") or [])

def _priority_has_text(task):
    zones = task.get("text_zones")
    if isinstance(zones, list):
        return len(zones) > 0
    mode = task.get("text_mode")
    if mode is None:
        return False
    text = str(mode).strip().casefold()
    return text in ("overlay", "text", "structured", "has_text", "yes", "true", "1")

def task_priority(task):
    risk = _priority_risk_value(task.get("risk_level") or task.get("art_direction") or task.get("risk"))
    section = str(task.get("section") or "").casefold()
    block_id = str(task.get("block") or task.get("block_id") or task.get("id") or task.get("task_id") or "")
    people = _priority_bool(task, "people_present", "has_people", "person_present")
    multi_source = _priority_source_count(task) > 1 or _priority_bool(task, "multi_source")
    text_rank = 0 if _priority_has_text(task) else 1
    section_rank = 0 if section == "key" else 1
    score = (
        risk * 100
        + section_rank * 20
        + (0 if people else 6)
        + (0 if multi_source else 3)
        + text_rank
    )
    return (score, block_id)

def tasks_from_pack(pack, src, out, only=None):
    with open(pack, encoding="utf-8") as f:
        d = json.load(f)
    if isinstance(d, dict):
        _raise_for_reserved_qc_keys(d, "pack")
    blocks = d.get("blocks") if isinstance(d, dict) else d
    listing = (d.get("listing") if isinstance(d, dict) else None) or "LISTING"
    pack_hash = file_sha12(pack)
    policy_hash = extract_policy_hash(d, pack) if isinstance(d, dict) else "none"
    tasks = []
    for b in blocks:
        _raise_for_reserved_qc_keys(b, "block[%s]" % (b.get("id") or b.get("block") or "?"))
        if isinstance(b.get("art_direction"), dict):
            _raise_for_reserved_qc_keys(b.get("art_direction"), "block[%s].art_direction" % (b.get("id") or b.get("block") or "?"))
        bid = str(b.get("id") or b.get("block") or "?")
        if only and bid not in only:
            continue
        size = SIZE_MAP.get(b.get("aspect", "1:1"), "1024x1024")
        files, missing = [], []
        for s in (b.get("source_images") or []):
            fp = os.path.join(src, s.get("file", ""))
            (files if os.path.isfile(fp) else missing).append(fp)
        deltas = [v.get("delta", "none") for v in (b.get("variants") or [])] or ["none"]
        for i, delta in enumerate(deltas, 1):
            prompt = build_prompt(b, delta)
            outp = os.path.join(out, "%s_%s_d%d.png" % (listing, bid, i))
            source_hash = ordered_source_hash(files) if files else "none"
            task = {
                "task_id": "%s_%s_d%d" % (listing, bid, i),
                "listing_id": listing, "pack_path": pack, "block": bid, "delta_i": i,
                "section": b.get("section"),
                "risk": b.get("risk"),
                "risk_level": b.get("risk_level") or (b.get("art_direction") or {}).get("risk_level"),
                "people_present": b.get("people_present", b.get("has_people", False)),
                "source_count": len(b.get("source_images") or []),
                "text_mode": b.get("text_mode", b.get("text")),
                "text_zones": b.get("text_zones"),
                "topology": b.get("topology"),
                "prompt": prompt, "prompt_hash": sha12(prompt),
                "source_hash": source_hash,
                "source_order": [Path(f).name for f in files],
                "policy_hash": policy_hash,
                "files": files, "missing": missing, "size": size, "output_path": outp,
            }
            task["identity"] = build_task_identity(task, pack_hash, "unknown", "none", "gpt-image-2")
            tasks.append(task)
    return tasks

class Governor:
    """Adaptive concurrency: probe K_START..K_MAX, tụt + backoff khi capacity, lưu ceiling."""
    def __init__(self, kstart, kmin, kmax):
        self.limit = max(kmin, min(kstart, kmax)); self.kmin = kmin; self.kmax = kmax
        self.active = 0; self.streak = 0; self.ceiling = kmax
        self.cv = threading.Condition()
    def acquire(self):
        with self.cv:
            while self.active >= self.limit:
                self.cv.wait()
            self.active += 1
    def release(self):
        with self.cv:
            self.active -= 1; self.cv.notify_all()
    def on_success(self):
        with self.cv:
            self.streak += 1
            if self.streak >= 3 and self.limit < min(self.kmax, self.ceiling):
                self.limit += 1; self.streak = 0
                log("  [gov] K -> %d (success streak)" % self.limit)
                self.cv.notify_all()
    def on_capacity(self):
        with self.cv:
            self.streak = 0; self.ceiling = max(self.kmin, self.limit - 1)
            self.limit = max(self.kmin, self.limit - 1)
            log("  [gov] capacity hit -> K %d, ceiling %d" % (self.limit, self.ceiling))

class Manifest:
    def __init__(self, path):
        self.path = path; self.lock = threading.Lock()
        self.data = {}
        self.meta = {}
        if os.path.isfile(path):
            try:
                raw = json.load(open(path, encoding="utf-8"))
                self.data = raw.get("tasks", {})
                self.meta = raw.get("run", {})
            except Exception:
                self.data = {}
    def get(self, tid):
        return self.data.get(tid)
    def put(self, tid, rec):
        with self.lock:
            self.data[tid] = rec
            self._write()
    def set_meta(self, meta):
        with self.lock:
            self.meta = meta
            self._write()
    def _write(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"run": self.meta, "tasks": self.data}, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)

def iso_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")

def bounded_text(value, limit=400):
    if value is None:
        return None
    text = str(value)
    if len(text) <= limit:
        return text
    return text[-limit:]

def maybe_file_sha12(path):
    try:
        if path and os.path.isfile(path):
            return file_sha12(path)
    except Exception:
        pass
    return None

def manifest_put_best_effort(man, tid, rec):
    try:
        man.put(tid, rec)
        return None
    except Exception as e:
        return bounded_text(e)

def manifest_put_terminal(man, tid, rec, attempts=3, sleep_fn=None):
    last = None
    for i in range(max(1, attempts)):
        try:
            man.put(tid, rec)
            return
        except Exception as e:
            last = e
            if sleep_fn and i < attempts - 1:
                sleep_fn(i)
    raise RuntimeError("manifest terminal write failed for %s after %d attempts: %s" % (tid, max(1, attempts), last))

class RunReport:
    def __init__(self, path, run_meta):
        self.path = Path(path)
        self.lock = threading.Lock()
        self.data = {
            "run": dict(run_meta or {}),
            "status": "running",
            "created_at": iso_now(),
            "finalized_at": None,
            "attempts": [],
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            raise FileExistsError("run report already exists: %s" % self.path)
        self._write()

    def start_attempt(self, task, attempt, worker_id):
        with self.lock:
            attempt_id = "%s-%s-%s" % (task["task_id"], worker_id, attempt)
            now = iso_now()
            identity = task.get("identity") or {}
            rec = {
                "attempt_id": attempt_id,
                "task_id": task.get("task_id"),
                "attempt": attempt,
                "worker_id": worker_id,
                "queue_at": now,
                "start_at": now,
                "end_at": None,
                "queued_at": now,
                "started_at": now,
                "ended_at": None,
                "duration_sec": None,
                "requested_size": task.get("size") or task.get("requested_size") or identity.get("requested_size"),
                "prompt_hash": task.get("prompt_hash") or identity.get("prompt_hash"),
                "prompt_bytes_hash": identity.get("prompt_bytes_hash"),
                "source_hash": task.get("source_hash") or identity.get("source_hash"),
                "source_order": list(task.get("source_order") or identity.get("source_order") or []),
                "task_identity_hash": identity.get("task_identity_hash"),
                "pack_path": task.get("pack_path"),
                "pack_hash": identity.get("pack_hash"),
                "policy_hash": task.get("policy_hash") or identity.get("policy_hash"),
                "backend_hash": identity.get("backend_hash"),
                "template_hash": identity.get("template_hash"),
                "model_id": identity.get("model_id"),
                "farm_hash": (self.data.get("run") or {}).get("farm_hash"),
                "artifact_path": None,
                "artifact_hash": None,
                "output_path": task.get("output_path"),
                "output_hash": None,
                "status": "running",
                "error": None,
            }
            self.data["attempts"].append(rec)
            self._write()
            return attempt_id

    def finish_attempt(self, attempt_id, result):
        with self.lock:
            rec = None
            for candidate in self.data["attempts"]:
                if candidate.get("attempt_id") == attempt_id:
                    rec = candidate
                    break
            if rec is None:
                raise KeyError("unknown attempt_id: %s" % attempt_id)
            ended = iso_now()
            rec["ended_at"] = ended
            rec["end_at"] = ended
            try:
                started = datetime.fromisoformat(rec["started_at"].replace("Z", "+00:00"))
                ended_dt = datetime.fromisoformat(ended.replace("Z", "+00:00"))
                rec["duration_sec"] = round((ended_dt - started).total_seconds(), 3)
            except Exception:
                rec["duration_sec"] = result.get("duration_sec")
            rec["status"] = result.get("status", rec.get("status"))
            rec["artifact_path"] = result.get("artifact_path", rec.get("artifact_path"))
            rec["artifact_hash"] = result.get("artifact_hash", rec.get("artifact_hash"))
            rec["output_path"] = result.get("output_path", rec.get("output_path"))
            rec["output_hash"] = result.get("output_hash", rec.get("output_hash"))
            if "duration_sec" in result:
                rec["duration_sec"] = result["duration_sec"]
            rec["error"] = bounded_text(result.get("error"))
            self._write()

    def annotate_attempt(self, attempt_id, fields):
        with self.lock:
            rec = None
            for candidate in self.data["attempts"]:
                if candidate.get("attempt_id") == attempt_id:
                    rec = candidate
                    break
            if rec is None:
                raise KeyError("unknown attempt_id: %s" % attempt_id)
            for key, value in (fields or {}).items():
                rec[key] = bounded_text(value) if key.endswith("error") else value
            self._write()

    def finalize(self, status):
        with self.lock:
            self.data["status"] = status
            self.data["finalized_at"] = iso_now()
            self._write()

    def _write(self):
        tmp = self.path.with_name(".%s.%s.tmp" % (self.path.name, threading.get_ident()))
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)

class RunLock:
    def __init__(self, path):
        self.path = Path(path)
        self.acquired = False
    def acquire(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if self._is_stale():
                self.path.unlink()
                fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            else:
                raise RuntimeError("render lock exists: %s" % self.path)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write("pid=%s\nstarted=%s\n" % (os.getpid(), time.strftime("%Y-%m-%dT%H:%M:%S")))
        self.acquired = True
    def release(self):
        if self.acquired:
            try:
                self.path.unlink()
            except FileNotFoundError:
                pass
            self.acquired = False
    def _is_stale(self):
        try:
            text = self.path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return False
        m = re.search(r"pid=(\d+)", text)
        if not m:
            return False
        return not pid_is_running(int(m.group(1)))

def pid_is_running(pid):
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            handle = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not handle:
                return ctypes.windll.kernel32.GetLastError() == 5
            code = wintypes.DWORD()
            ok = ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
            ctypes.windll.kernel32.CloseHandle(handle)
            return bool(ok) and code.value == 259
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False

def is_done(task, man, force=False):
    if force:
        return False
    rec = man.get(task["task_id"])
    if not rec or rec.get("status") != "done":
        return False
    if rec.get("prompt_hash") != task["prompt_hash"] or rec.get("source_hash") != task["source_hash"]:
        return False
    identity = task.get("identity")
    if not identity or rec.get("identity") != identity:
        return False
    expected_output_hash = rec.get("output_hash")
    if not expected_output_hash:
        return False
    ok_png, _, _ = validate_png(task["output_path"], task["size"])
    if not ok_png:
        return False
    try:
        return file_sha12(task["output_path"]) == expected_output_hash
    except OSError:
        return False
    return False

def run_one(task, backend, input_flag, retries, gov, man, backoffs, timeout_sec, backend_timeout_sec, backend_retries, single_pass, bash_path=None, run_report=None):
    tid = task["task_id"]
    if task["missing"]:
        manifest_put_terminal(man, tid, {**_rec(task), "status": "failed", "error": "missing source: " + ",".join(os.path.basename(m) for m in task["missing"])})
        log("  MISSING-SRC   %s" % tid); return False
    manifest_put_best_effort(man, tid, {**_rec(task), "status": "running"})
    last = ""
    for attempt in range(1, retries + 1):
        tmp_out = "%s.tmp.%s.%s.png" % (task["output_path"], os.getpid(), threading.get_ident())
        try:
            os.remove(tmp_out)
        except FileNotFoundError:
            pass
        cmd_task = dict(task)
        cmd_task["output_path"] = tmp_out
        cmd = build_backend_cmd(
            cmd_task,
            backend,
            input_flag,
            backend_timeout_sec=backend_timeout_sec,
            backend_retries=backend_retries,
            single_pass=single_pass,
            bash_path=bash_path,
        )
        worker_id = "worker-%s" % threading.get_ident()
        attempt_id = run_report.start_attempt(task, attempt, worker_id) if run_report else None
        t0 = time.time()
        acquired = False
        terminal = None
        base_exc = None
        try:
            try:
                gov.acquire()
                acquired = True
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_sec)
                dt = round(time.time() - t0, 1)
            except subprocess.TimeoutExpired as e:
                dt = round(time.time() - t0, 1)
                r = None
                last = "timeout after %ss: %s" % (timeout_sec, (e.stderr or e.stdout or ""))
                terminal = {
                    "status": "timeout",
                    "artifact_path": tmp_out,
                    "artifact_hash": maybe_file_sha12(tmp_out),
                    "error": last[-160:],
                    "duration_sec": dt,
                }
            except (KeyboardInterrupt, SystemExit) as e:
                dt = round(time.time() - t0, 1)
                last = repr(e)
                base_exc = e
                terminal = {
                    "status": "failed",
                    "artifact_path": tmp_out,
                    "artifact_hash": maybe_file_sha12(tmp_out),
                    "error": last[-160:],
                    "duration_sec": dt,
                }
            except Exception as e:
                dt = round(time.time() - t0, 1)
                r = None
                last = repr(e)
                terminal = {
                    "status": "failed",
                    "artifact_path": tmp_out,
                    "artifact_hash": maybe_file_sha12(tmp_out),
                    "error": last[-160:],
                    "duration_sec": dt,
                }
            finally:
                if acquired:
                    gov.release()

            if terminal is None:
                try:
                    if r is not None:
                        last = ((r.stderr or "") + "\n" + (r.stdout or ""))[-400:]
                    ok_png, png_msg, actual_size = validate_png(tmp_out, task["size"])
                    if r is not None and r.returncode == 0 and ok_png:
                        os.replace(tmp_out, task["output_path"])
                        gov.on_success()
                        output_hash = file_sha12(task["output_path"])
                        terminal = {
                            "status": "done",
                            "artifact_path": task["output_path"],
                            "artifact_hash": output_hash,
                            "output_path": task["output_path"],
                            "output_hash": output_hash,
                            "duration_sec": dt,
                            "actual_size": actual_size,
                        }
                    else:
                        if r is not None and r.returncode == 0 and not ok_png:
                            last = png_msg
                        terminal = {
                            "status": "failed",
                            "artifact_path": tmp_out,
                            "artifact_hash": maybe_file_sha12(tmp_out),
                            "error": last[-160:],
                            "duration_sec": dt,
                        }
                except (KeyboardInterrupt, SystemExit) as e:
                    base_exc = e
                    last = repr(e)
                    terminal = {
                        "status": "failed",
                        "artifact_path": tmp_out if os.path.exists(tmp_out) else task["output_path"],
                        "artifact_hash": maybe_file_sha12(tmp_out) or maybe_file_sha12(task["output_path"]),
                        "error": last[-160:],
                        "duration_sec": round(time.time() - t0, 1),
                    }
                except Exception as e:
                    last = repr(e)
                    terminal = {
                        "status": "failed",
                        "artifact_path": tmp_out if os.path.exists(tmp_out) else task["output_path"],
                        "artifact_hash": maybe_file_sha12(tmp_out) or maybe_file_sha12(task["output_path"]),
                        "error": last[-160:],
                        "duration_sec": round(time.time() - t0, 1),
                    }
        finally:
            if terminal is None:
                terminal = {
                    "status": "failed",
                    "artifact_path": tmp_out,
                    "artifact_hash": maybe_file_sha12(tmp_out),
                    "error": "attempt ended without terminal result",
                    "duration_sec": round(time.time() - t0, 1),
                }

        if base_exc is not None:
            if run_report:
                run_report.finish_attempt(attempt_id, terminal)
            try:
                manifest_put_terminal(man, tid, {**_rec(task), "status": "failed", "retry_count": attempt, "error": bounded_text(terminal.get("error"))})
            except RuntimeError as e:
                if run_report:
                    try:
                        run_report.annotate_attempt(attempt_id, {"manifest_error": str(e)})
                    except Exception:
                        pass
                raise RuntimeError(str(e)) from base_exc
            raise base_exc

        if terminal["status"] == "done":
            done_rec = {**_rec(task), "status": "done", "sec": terminal.get("duration_sec"), "retry_count": attempt - 1, "actual_size": terminal.get("actual_size"), "output_hash": terminal.get("output_hash")}
            try:
                manifest_put_terminal(man, tid, done_rec)
            except RuntimeError as e:
                terminal = {**terminal, "status": "failed", "error": bounded_text(e)}
                if run_report:
                    run_report.finish_attempt(attempt_id, terminal)
                raise
            if run_report:
                run_report.finish_attempt(attempt_id, terminal)
            log("  DONE %-22s %ss (try %d)" % (tid, terminal.get("duration_sec"), attempt))
            return "done"

        cap = any(k in (terminal.get("error") or last).lower() for k in CAP_RE)
        if attempt >= retries:
            failed_rec = {**_rec(task), "status": "failed", "retry_count": retries, "error": bounded_text(terminal.get("error"))}
            try:
                manifest_put_terminal(man, tid, failed_rec)
            except RuntimeError as e:
                terminal = {**terminal, "status": "failed", "error": bounded_text(e)}
                if run_report:
                    run_report.finish_attempt(attempt_id, terminal)
                raise
            if run_report:
                run_report.finish_attempt(attempt_id, terminal)
            log("  FAIL %-22s try %d :: %s" % (tid, attempt, (terminal.get("error") or "")[-90:]))
            return False

        manifest_put_best_effort(man, tid, {**_rec(task), "status": "running", "retry_count": attempt, "error": bounded_text(terminal.get("error"))})
        if run_report:
            run_report.finish_attempt(attempt_id, terminal)
        if cap:
            gov.on_capacity()
            bo = backoffs[min(attempt - 1, len(backoffs) - 1)]
            log("  CAPACITY %-18s try %d, backoff %ss" % (tid, attempt, bo)); time.sleep(bo)
        else:
            log("  FAIL %-22s try %d :: %s" % (tid, attempt, (terminal.get("error") or last)[-90:]))
            if attempt < retries:
                time.sleep(15)
    return False

def _rec(t):
    rec = {"task_id": t["task_id"], "listing_id": t.get("listing_id"), "pack_path": t.get("pack_path"),
            "prompt_hash": t["prompt_hash"], "source_hash": t["source_hash"],
            "output_path": t["output_path"], "backend": "gpt-image-2-composite"}
    if t.get("identity"):
        rec["identity"] = t["identity"]
    return rec

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--listing-dir", action="append", default=[])
    ap.add_argument("--jobs", default=None, help="json = list of listing-dirs")
    ap.add_argument("--pack"); ap.add_argument("--src"); ap.add_argument("--out")
    ap.add_argument("--backend-script", default=DEFAULT_BACKEND)
    ap.add_argument("--input-flag", default="--input")
    ap.add_argument("--blocks", default=None)
    ap.add_argument("--kstart", type=int, default=2); ap.add_argument("--kmin", type=int, default=1); ap.add_argument("--kmax", type=int, default=4)
    ap.add_argument("--retries", type=int, default=2)
    ap.add_argument("--timeout-sec", type=int, default=1200)
    ap.add_argument("--backend-timeout-sec", type=int, default=None, help="timeout for one codex exec inside the backend; default caps at 900s")
    ap.add_argument("--backend-retries", type=int, default=1, help="backend-internal retries; keep 1 so farm owns retry/manifest state")
    ap.add_argument("--allow-self-review", action="store_true", help="allow codex backend to self-critique/regenerate; slower, use for isolated rerenders only")
    ap.add_argument("--allow-parallel-codex", action="store_true", help="permit concurrent codex native image jobs; off by default to avoid generated-image artifact races")
    ap.add_argument("--effort", default=None, help="reasoning_effort worker (low/medium) -> env GIMG_EFFORT")
    ap.add_argument("--manifest", default=None, help="override manifest path")
    ap.add_argument("--force", action="store_true", help="re-render selected tasks even when manifest hash says done")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    dirs = list(a.listing_dir)
    if a.jobs:
        dirs += json.load(open(a.jobs, encoding="utf-8"))
    triples = []
    for d in dirs:
        triples.append(resolve_listing_dir(d))
    if a.pack and a.src and a.out:
        triples.append((a.pack, a.src, a.out))
    if not triples:
        sys.exit("FAIL: cần --listing-dir / --jobs / (--pack --src --out)")

    only = set(x.strip() for x in a.blocks.split(",")) if a.blocks else None
    all_tasks = []
    for pack, src, out in triples:
        os.makedirs(out, exist_ok=True)
        all_tasks += tasks_from_pack(pack, src, out, only)

    man_path = a.manifest or os.path.join(os.path.dirname(triples[0][2]), "render_manifest.json") \
        if len(triples) == 1 else (a.manifest or "render_manifest.json")
    man = Manifest(man_path)
    try:
        backend, runtime_backend_hash = resolve_backend_script(a.backend_script)
    except RuntimeError as e:
        sys.exit("FAIL: %s" % e)
    try:
        runtime_template_hash = template_hash_for_backend(backend)
        bash_path = None if str(backend).lower().endswith(".py") else resolve_bash_path()
    except RuntimeError as e:
        sys.exit("FAIL: %s" % e)
    bind_task_identities(all_tasks, backend_hash=runtime_backend_hash, template_hash=runtime_template_hash)

    if a.dry_run:
        todo = sorted([t for t in all_tasks if not is_done(t, man, force=a.force)], key=task_priority)
        done_already = len(all_tasks) - len(todo)
        log("FARM v2: %d tasks (%d done/skip, %d todo). manifest=%s. dry_run=%s" %
            (len(all_tasks), done_already, len(todo), man_path, a.dry_run))
        for t in todo:
            man.put(t["task_id"], {**_rec(t), "status": "pending"})
            tag = "MISSING-SRC" if t["missing"] else "PLAN"
            log("  %-11s %s  size=%s  +%d input  ph=%s sh=%s" %
                (tag, t["task_id"], t["size"], len(t["files"]), t["prompt_hash"], t["source_hash"]))
        log("\nDRY-RUN: manifest sinh, 0 render. Người xem -> gõ 'chạy thật' -> bỏ --dry-run.")
        return

    env = dict(os.environ)
    if a.effort:
        env["GIMG_EFFORT"] = a.effort
    os.environ.update(env)  # subprocess kế thừa
    todo = sorted([t for t in all_tasks if not is_done(t, man, force=a.force)], key=task_priority)
    done_already = len(all_tasks) - len(todo)
    log("FARM v2: %d tasks (%d done/skip, %d todo). manifest=%s. dry_run=%s" %
        (len(all_tasks), done_already, len(todo), man_path, a.dry_run))
    run_root = os.path.dirname(triples[0][2]) if len(triples) == 1 else os.getcwd()
    lock = RunLock(os.path.join(run_root, ".render.lock"))
    lock.acquire()
    run_report = None
    try:
        run_id_base = time.strftime("%Y%m%d-%H%M%S")
        run_id = run_id_base
        run_dir = os.path.join(run_root, "render_runs", run_id)
        suffix = 1
        while os.path.exists(run_dir):
            run_id = "%s-%02d" % (run_id_base, suffix)
            run_dir = os.path.join(run_root, "render_runs", run_id)
            suffix += 1
        os.makedirs(run_dir)
        snap_backend = os.path.join(run_dir, os.path.basename(backend))
        shutil.copy2(backend, snap_backend)
        shutil.copy2(__file__, os.path.join(run_dir, "render_farm.py"))
        for pack, _, _ in triples:
            if os.path.isfile(pack):
                shutil.copy2(pack, os.path.join(run_dir, os.path.basename(pack)))
        try:
            codex_version = subprocess.run(["codex", "--version"], capture_output=True, text=True, timeout=15).stdout.strip()
        except Exception as e:
            codex_version = "unavailable: %s" % e
        run_meta = {
            "run_id": run_id,
            "run_dir": run_dir,
            "backend": snap_backend,
            "backend_hash": file_sha12(snap_backend),
            "farm_hash": file_sha12(os.path.join(run_dir, "render_farm.py")),
            "codex_version": codex_version,
            "input_flag": a.input_flag,
            "timeout_sec": a.timeout_sec,
            "allow_parallel_codex": bool(a.allow_parallel_codex),
        }
        man.set_meta(run_meta)
        run_report = RunReport(os.path.join(run_dir, "run_report.json"), run_meta)
        kmax = effective_codex_kmax(a.kmax, a.allow_parallel_codex)
        kstart = min(a.kstart, kmax)
        if kmax != a.kmax:
            log("FARM concurrency: codex native serialized (effective K=1). Use --allow-parallel-codex only after artifact isolation is proven.")
        gov = Governor(kstart, a.kmin, kmax)
        backoffs = [60, 180, 300, 300]
        backend_timeout_sec = a.backend_timeout_sec
        if backend_timeout_sec is None:
            backend_timeout_sec = min(max(60, a.timeout_sec - 120), 900)
        t0 = time.time(); results = []
        from concurrent.futures import ThreadPoolExecutor, as_completed
        with ThreadPoolExecutor(max_workers=kmax) as ex:
            futs = {
                ex.submit(
                    run_one,
                    t,
                    snap_backend,
                    a.input_flag,
                    a.retries,
                    gov,
                    man,
                    backoffs,
                    a.timeout_sec,
                    backend_timeout_sec,
                    a.backend_retries,
                    not a.allow_self_review,
                    bash_path,
                    run_report,
                ): t
                for t in todo
            }
            for f in as_completed(futs):
                results.append(f.result())
        run_report.finalize("done" if all(r == "done" for r in results) else "failed")
    finally:
        if run_report:
            try:
                if run_report.data.get("finalized_at") is None:
                    run_report.finalize("failed")
            except Exception:
                pass
        lock.release()
    ok = results.count("done"); nfail = sum(1 for r in results if r != "done")
    failed_ids = [tid for tid, rec in man.data.items() if rec.get("status") == "failed"]
    log("\nFARM DONE %.0fs: %d done, %d failed, ceiling K=%d. manifest=%s" %
        (time.time() - t0, ok, nfail, gov.ceiling, man_path))
    if failed_ids:
        log("  FAILED: %s — chạy lại lệnh (resume tự skip done)." % ", ".join(failed_ids))

if __name__ == "__main__":
    main()
