# -*- coding: utf-8 -*-
# render_farm.py v0.1 — SONG SONG HOÁ render (pool K worker) cho pipeline composite.
# Đọc pack (schema như img_loop) -> build jobs (block x variant) -> chạy backend
# gpt-image-2-composite ĐỒNG THỜI với concurrency cap + retry/backoff.
# reasoning_effort truyền qua env GIMG_EFFORT (backend đọc). KHÔNG thay img_loop
# (v0.1 tuần tự vẫn là bản render đơn); farm = lớp SCALE cho nhiều ảnh/nhiều listing.
#
# Dùng (1 listing):
#   python tools/render_farm.py --pack listings/{id}/pack/pack_render.json \
#     --src listings/{id}/raw --out listings/{id}/out \
#     --backend-script tools/gpt-image-2-composite --workers 3 --effort low
#
# TRẦN CỨNG = rate-limit ChatGPT sub. workers cao quá -> "at capacity" hàng loạt.
# Khuyến nghị workers 2-4. Chất lượng ảnh KHÔNG đổi theo workers/effort.
import argparse, json, os, subprocess, sys, time, threading
from concurrent.futures import ThreadPoolExecutor, as_completed

SIZE_MAP = {"1:1": "1024x1024", "3:4": "1024x1536", "4:3": "1536x1024"}
_lock = threading.Lock()
def log(m):
    with _lock: print(m, flush=True)

def build_prompt(b, delta):
    parts = [b.get("prompt", "").strip()]
    if delta and delta != "none": parts.append("VARIANT DELTA: " + delta)
    neg = b.get("negative", "").strip()
    if neg: parts.append("NEGATIVE (do NOT include any of these): " + neg)
    return " ".join(p for p in parts if p)

def jobs_from_pack(pack_path, src, out, only=None):
    d = json.load(open(pack_path, encoding="utf-8"))
    blocks = d.get("blocks") if isinstance(d, dict) else d
    listing = (d.get("listing") if isinstance(d, dict) else None) or "LISTING"
    jobs = []
    for b in blocks:
        bid = str(b.get("id") or b.get("block") or "?")
        if only and bid not in only: continue
        size = SIZE_MAP.get(b.get("aspect", "1:1"), "1024x1024")
        files = []
        for s in (b.get("source_images") or []):
            fp = os.path.join(src, s.get("file", ""))
            if os.path.isfile(fp): files.append(fp)
        deltas = [v.get("delta", "none") for v in (b.get("variants") or [])] or ["none"]
        for i, delta in enumerate(deltas, 1):
            outp = os.path.join(out, "%s_%s_d%d.png" % (listing, bid, i))
            jobs.append({"block": bid, "di": i, "prompt": build_prompt(b, delta),
                         "size": size, "outp": outp, "files": files})
    return jobs

def run_job(job, backend, input_flag, retries, env):
    if os.path.isfile(job["outp"]):
        return {"block": job["block"], "delta": job["di"], "file": job["outp"], "status": "SKIP-EXISTS"}
    cmd = ["bash", backend, job["prompt"], job["outp"], "--size", job["size"]]
    for f in job["files"]: cmd += [input_flag, f]
    last = ""
    for attempt in range(1, retries + 1):
        t0 = time.time()
        r = subprocess.run(cmd, capture_output=True, text=True, env=env)
        dt = round(time.time() - t0, 1)
        if r.returncode == 0 and os.path.isfile(job["outp"]):
            return {"block": job["block"], "delta": job["di"], "file": job["outp"], "status": "OK", "sec": dt}
        last = (r.stderr or "")[-300:]
        log("  [%s d%d] attempt %d FAIL %ss :: %s" % (job["block"], job["di"], attempt, dt, last[-100:]))
        if attempt < retries: time.sleep(min(attempt * 15, 60))
    return {"block": job["block"], "delta": job["di"], "file": job["outp"], "status": "FAIL", "note": last}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack", required=True); ap.add_argument("--src", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--backend-script", required=True)
    ap.add_argument("--input-flag", default="--input")
    ap.add_argument("--blocks", default=None)
    ap.add_argument("--workers", type=int, default=3, help="concurrency (2-4 khuyến nghị; cao quá = capacity errors)")
    ap.add_argument("--retries", type=int, default=4)
    ap.add_argument("--effort", default=None, help="codex reasoning_effort low/medium/high -> env GIMG_EFFORT")
    ap.add_argument("--max-renders", type=int, default=999)
    a = ap.parse_args()
    only = set(x.strip() for x in a.blocks.split(",")) if a.blocks else None
    os.makedirs(a.out, exist_ok=True)
    jobs = jobs_from_pack(a.pack, a.src, a.out, only)
    todo = [j for j in jobs if not os.path.isfile(j["outp"])]
    if len(todo) > a.max_renders:
        sys.exit("FAIL quota-guard: %d render > tran %d" % (len(todo), a.max_renders))
    env = dict(os.environ)
    if a.effort: env["GIMG_EFFORT"] = a.effort
    log("FARM: %d jobs, %d to render, workers=%d, effort=%s" % (len(jobs), len(todo), a.workers, a.effort))
    t0 = time.time(); results = []
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = {ex.submit(run_job, j, a.backend_script, a.input_flag, a.retries, env): j for j in jobs}
        for f in as_completed(futs):
            res = f.result(); results.append(res)
            log("  %-12s block %s d%d %s" % (res["status"], res["block"], res["delta"], res.get("sec", "")))
    rp = os.path.join(a.out, "run_report.json")
    json.dump({"renders": results}, open(rp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    ok = sum(1 for r in results if r["status"] == "OK")
    fail = [r for r in results if r["status"] == "FAIL"]
    log("\nFARM DONE %.0fs: %d OK / %d. FAIL: %s. Report: %s" %
        (time.time() - t0, ok, len(results), [r["block"] for r in fail] or "none", rp))

if __name__ == "__main__":
    main()
