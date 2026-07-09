#!/usr/bin/env python3
# img_loop.py v0.1 — DUONG A: pack JSON -> gpt-image-2 qua codex bridge -> anh ve dia dung ten
# FORK B: stdlib-only. Orchestration + lint deterministic; KHONG cham noi dung prompt (Pass 3 la nao).
# Backend mac dinh: oakplank/claude-gpt-image-bridge (bash wrapper, dung ChatGPT subscription).
# CHUA VERIFY tren may target: (1) bridge co nhan INPUT anh nguon khong -> --input-flag;
# (2) quality tuong duong Extra High. Smoke test la gate truoc khi chay that.
#
# LINT ENCODE TU CHAIN v3.7 (code lam so, khong tin nhan JSON mu):
#   L1: path=E ma so anh nguon truth-role (R1/R5) != 1 -> auto-downgrade G-COMPOSITE,
#       gan FRONT-SWAP-EXPECTED (Luat 15b 1-base).
#   L2: path=C -> KHONG BAO GIO truyen file scan/anh nguon vao lenh render (giay to = composite hau ky).
#   L3: thieu file nguon -> block HOLD, khong render mu (PRE-FLIGHT).
#   L4: variants rong -> render dung 1 ban base (delta:none), khong reroll.
#
# DUNG:
#   Smoke (1 block 0-truth, do latency + chu Viet):
#     python img_loop.py --pack pack.json --src D:\RAW --out D:\OUT --blocks 03 --max-renders 2
#   Dry-run (in lenh, 0 ton quota):  them --dry-run
#   Chay that pilot:                 --blocks 01,05,11
#   Input-flag (khi da verify bridge nhan anh): --input-flag "--image"

import argparse, json, os, subprocess, sys, time

TRUTH_ROLES = {"R1", "R5"}          # mat in bao bi + scan giay to
SIZE_MAP = {"1:1": "1024x1024", "3:4": "1024x1536", "4:3": "1536x1024"}  # PROVISIONAL — upscale hau ky

def log(msg): print(msg, flush=True)

def load_pack(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict):
        blocks, listing = data.get("blocks"), data.get("listing")
    else:
        blocks, listing = data, None
    if not isinstance(blocks, list) or not blocks:
        sys.exit("FAIL: pack JSON khong co danh sach block.")
    return blocks, listing

def lint_block(b, srcdir):
    """Tra ve (path_hieu_luc, front_swap, hold_reason, src_files)."""
    path = (b.get("path") or "G").upper().split("-")[0]  # "G-COMPOSITE" -> G
    srcs = b.get("source_images") or []
    files, missing = [], []
    for s in srcs:
        fp = os.path.join(srcdir, s.get("file", ""))
        (files if os.path.isfile(fp) else missing).append(fp)
    truth_n = sum(1 for s in srcs if (s.get("role") or "").upper() in TRUTH_ROLES)
    front_swap = False
    if path == "E" and truth_n != 1:                       # L1
        path, front_swap = "G", True
    if path == "C":                                        # L2
        files = []                                         # cam truyen scan vao render
        missing = []                                       # C khong can nguon de render khung
    hold = None
    if missing:                                            # L3
        hold = "HOLD thieu nguon: " + ", ".join(os.path.basename(m) for m in missing)
    return path, front_swap, hold, files

def build_prompt(b, delta):
    parts = [b.get("prompt", "").strip()]
    if delta and delta != "none":
        parts.append("VARIANT DELTA: " + delta)
    neg = b.get("negative", "").strip()
    if neg:
        parts.append("NEGATIVE (do NOT include any of these): " + neg)
    return " ".join(p for p in parts if p)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack", required=True, help="PHU LUC JSON cua pack (Pass 3)")
    ap.add_argument("--src", required=True, help="folder anh RAW manifest")
    ap.add_argument("--out", required=True, help="folder output")
    ap.add_argument("--listing", default=None, help="listing id (mac dinh: lay tu pack neu co)")
    ap.add_argument("--blocks", default=None, help="chi chay cac block id, phay cach: 01,05,11")
    ap.add_argument("--backend-script", default=os.path.expanduser(
        "~/.claude/skills/gpt-image-bridge/bin/gpt-image-2"))
    ap.add_argument("--input-flag", default=None,
        help="flag backend nhan anh nguon (vd --image). CHUA set = KHONG truyen nguon + canh bao")
    ap.add_argument("--max-renders", type=int, default=12, help="quota guard: tran so lenh render/lan chay")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    blocks, pack_listing = load_pack(a.pack)
    listing = a.listing or pack_listing or "LISTING"
    only = set(x.strip() for x in a.blocks.split(",")) if a.blocks else None
    os.makedirs(a.out, exist_ok=True)

    plan, warns = [], []
    for b in blocks:
        bid = str(b.get("id") or b.get("block") or "?")
        if only and bid not in only:
            continue
        path, fswap, hold, files = lint_block(b, a.src)
        deltas = [v.get("delta", "none") for v in (b.get("variants") or [])] or ["none"]  # L4
        if hold:
            plan.append((bid, path, fswap, hold, [], files)); continue
        if files and not a.input_flag:
            warns.append(f"[{bid}] block co {len(files)} anh nguon nhung backend CHUA co --input-flag "
                         f"-> render se THIEU nguon (text-only) = SAI cho block truth. "
                         f"Smoke chi nen chay block 0-truth toi khi verify.")
        plan.append((bid, path, fswap, None, deltas, files))

    n_renders = sum(len(p[4]) for p in plan)
    if n_renders > a.max_renders:
        sys.exit(f"FAIL quota-guard: ke hoach {n_renders} render > tran {a.max_renders}. "
                 f"Thu hep --blocks hoac nang --max-renders co chu dich.")
    for w in warns: log("CANH BAO " + w)

    report = []
    for bid, path, fswap, hold, deltas, files in plan:
        if hold:
            log(f"[{bid}] {hold}"); report.append({"block": bid, "status": "HOLD", "note": hold}); continue
        for i, delta in enumerate(deltas, 1):
            outp = os.path.join(a.out, f"{listing}_{bid}_d{i}.png")
            if os.path.isfile(outp):                        # resume/idempotent
                log(f"[{bid} d{i}] SKIP da ton tai: {outp}")
                report.append({"block": bid, "delta": i, "status": "SKIP-EXISTS", "file": outp}); continue
            b_full = next(x for x in blocks if str(x.get("id") or x.get("block")) == bid)
            prompt = build_prompt(b_full, delta)
            size = SIZE_MAP.get(b_full.get("aspect", "1:1"), "1024x1024")
            cmd = ["bash", a.backend_script, prompt, outp, "--size", size]
            if a.input_flag:
                for fp in files: cmd += [a.input_flag, fp]
            tag = "G-COMPOSITE·FRONT-SWAP-EXPECTED" if fswap else ("PATH " + path)
            log(f"[{bid} d{i}] {tag} -> render...")
            if a.dry_run:
                log("  DRY: " + " ".join(cmd[:2]) + f" '<prompt {len(prompt)} ky tu>' {outp} --size {size}"
                    + (f" +{len(files)} input" if a.input_flag else ""))
                report.append({"block": bid, "delta": i, "status": "DRY", "front_swap": fswap}); continue
            t0 = time.time()
            r = subprocess.run(cmd, capture_output=True, text=True)
            dt = round(time.time() - t0, 1)
            ok = (r.returncode == 0) and os.path.isfile(outp)
            st = "OK" if ok else "FAIL"
            log(f"  {st} {dt}s -> {outp}" + ("" if ok else f"\n  stderr: {r.stderr[-400:]}"))
            report.append({"block": bid, "delta": i, "status": st, "sec": dt,
                           "file": outp, "front_swap": fswap, "path": path})

    rp = os.path.join(a.out, "run_report.json")
    with open(rp, "w", encoding="utf-8") as f:
        json.dump({"listing": listing, "renders": report, "warns": warns}, f, ensure_ascii=False, indent=1)
    nok = sum(1 for r in report if r.get("status") == "OK")
    log(f"\nXONG: {nok} OK / {len(report)} muc. Report: {rp}")
    log("NHAC: anh PATH G-COMPOSITE·FRONT-SWAP-EXPECTED -> FRONT_SWAP_SOP; "
        "moi anh van PHAI qua PRE-QC (Claude vision) + Pass 4 truoc khi dang.")

if __name__ == "__main__":
    main()
