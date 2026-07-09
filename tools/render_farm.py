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
import argparse, hashlib, json, os, re, subprocess, sys, threading, time
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

SIZE_MAP = {"1:1": "1024x1024", "3:4": "1024x1536", "4:3": "1536x1024"}
CAP_RE = ("at capacity", "rate limit", "rate-limit", "overloaded", "try again", "temporarily", "timed out", "429")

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
    """listings/{id} -> (pack, src, out). Ưu tiên pack_render.json."""
    pack = os.path.join(d, "pack", "pack_render.json")
    if not os.path.isfile(pack):
        pack = os.path.join(d, "pack", "pack.json")
    return pack, os.path.join(d, "raw"), os.path.join(d, "out")

def tasks_from_pack(pack, src, out, only=None):
    d = json.load(open(pack, encoding="utf-8"))
    blocks = d.get("blocks") if isinstance(d, dict) else d
    listing = (d.get("listing") if isinstance(d, dict) else None) or "LISTING"
    tasks = []
    for b in blocks:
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
            src_sig = "|".join(file_sig(f) for f in files)
            tasks.append({
                "task_id": "%s_%s_d%d" % (listing, bid, i),
                "listing_id": listing, "pack_path": pack, "block": bid, "delta_i": i,
                "prompt": prompt, "prompt_hash": sha12(prompt),
                "source_hash": sha12(src_sig) if files else "none",
                "files": files, "missing": missing, "size": size, "output_path": outp,
            })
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
        if os.path.isfile(path):
            try:
                self.data = json.load(open(path, encoding="utf-8")).get("tasks", {})
            except Exception:
                self.data = {}
    def get(self, tid):
        return self.data.get(tid)
    def put(self, tid, rec):
        with self.lock:
            self.data[tid] = rec
            tmp = self.path + ".tmp"
            json.dump({"tasks": self.data}, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)

def is_done(task, man):
    rec = man.get(task["task_id"])
    if rec and rec.get("status") == "done" and os.path.isfile(task["output_path"]) \
       and rec.get("prompt_hash") == task["prompt_hash"] and rec.get("source_hash") == task["source_hash"]:
        return True
    return False

def run_one(task, backend, input_flag, retries, gov, man, backoffs):
    tid = task["task_id"]
    if task["missing"]:
        man.put(tid, {**_rec(task), "status": "failed", "error": "missing source: " + ",".join(os.path.basename(m) for m in task["missing"])})
        log("  MISSING-SRC   %s" % tid); return "failed"
    man.put(tid, {**_rec(task), "status": "running"})
    cmd = ["bash", to_bash_path(backend), task["prompt"], to_bash_path(task["output_path"]), "--size", task["size"]]
    for f in task["files"]:
        cmd += [input_flag, to_bash_path(f)]
    last = ""
    for attempt in range(1, retries + 1):
        gov.acquire()
        try:
            t0 = time.time()
            r = subprocess.run(cmd, capture_output=True, text=True)
            dt = round(time.time() - t0, 1)
        finally:
            gov.release()
        if r.returncode == 0 and os.path.isfile(task["output_path"]):
            gov.on_success()
            man.put(tid, {**_rec(task), "status": "done", "sec": dt, "retry_count": attempt - 1})
            log("  DONE %-22s %ss (try %d)" % (tid, dt, attempt))
            return "done"
        last = (r.stderr or "")[-400:]
        cap = any(k in last.lower() for k in CAP_RE)
        man.put(tid, {**_rec(task), "status": "running", "retry_count": attempt, "error": last[-160:]})
        if cap:
            gov.on_capacity()
            bo = backoffs[min(attempt - 1, len(backoffs) - 1)]
            log("  CAPACITY %-18s try %d, backoff %ss" % (tid, attempt, bo)); time.sleep(bo)
        else:
            log("  FAIL %-22s try %d :: %s" % (tid, attempt, last[-90:]))
            if attempt < retries:
                time.sleep(15)
    man.put(tid, {**_rec(task), "status": "failed", "retry_count": retries, "error": last[-160:]})
    return "failed"

def _rec(t):
    return {"task_id": t["task_id"], "listing_id": t["listing_id"], "pack_path": t["pack_path"],
            "prompt_hash": t["prompt_hash"], "source_hash": t["source_hash"],
            "output_path": t["output_path"], "backend": "gpt-image-2-composite"}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--listing-dir", action="append", default=[])
    ap.add_argument("--jobs", default=None, help="json = list of listing-dirs")
    ap.add_argument("--pack"); ap.add_argument("--src"); ap.add_argument("--out")
    ap.add_argument("--backend-script", default="tools/gpt-image-2-composite")
    ap.add_argument("--input-flag", default="--input")
    ap.add_argument("--blocks", default=None)
    ap.add_argument("--kstart", type=int, default=2); ap.add_argument("--kmin", type=int, default=1); ap.add_argument("--kmax", type=int, default=4)
    ap.add_argument("--retries", type=int, default=4)
    ap.add_argument("--effort", default=None, help="reasoning_effort worker (low/medium) -> env GIMG_EFFORT")
    ap.add_argument("--manifest", default=None, help="override manifest path")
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

    todo = [t for t in all_tasks if not is_done(t, man)]
    done_already = len(all_tasks) - len(todo)
    log("FARM v2: %d tasks (%d done/skip, %d todo). manifest=%s. dry_run=%s" %
        (len(all_tasks), done_already, len(todo), man_path, a.dry_run))

    if a.dry_run:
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
    # resolve backend-script -> absolute (default tương đối không chạy từ cwd khác harness root)
    backend = a.backend_script
    if not os.path.isfile(backend):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        cand = os.path.join(root, backend)
        if os.path.isfile(cand):
            backend = cand
    if not os.path.isfile(backend):
        sys.exit("FAIL: backend-script không tìm thấy: %s" % a.backend_script)
    gov = Governor(a.kstart, a.kmin, a.kmax)
    backoffs = [60, 180, 300, 300]
    t0 = time.time(); results = []
    from concurrent.futures import ThreadPoolExecutor, as_completed
    with ThreadPoolExecutor(max_workers=a.kmax) as ex:
        futs = {ex.submit(run_one, t, backend, a.input_flag, a.retries, gov, man, backoffs): t for t in todo}
        for f in as_completed(futs):
            results.append(f.result())
    ok = results.count("done"); nfail = results.count("failed")
    failed_ids = [tid for tid, rec in man.data.items() if rec.get("status") == "failed"]
    log("\nFARM DONE %.0fs: %d done, %d failed, ceiling K=%d. manifest=%s" %
        (time.time() - t0, ok, nfail, gov.ceiling, man_path))
    if failed_ids:
        log("  FAILED: %s — chạy lại lệnh (resume tự skip done)." % ", ".join(failed_ids))

if __name__ == "__main__":
    main()
