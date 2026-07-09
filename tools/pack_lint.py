# -*- coding: utf-8 -*-
# pack_lint.py — VALIDATE pack.json theo CONTRACT render pipeline (Phase 1).
# Bảo đảm mọi pack vào render_farm cùng hình dạng. Chạy trước dry-run/real.
# Dùng: python tools/pack_lint.py --pack listings/{id}/pack/pack_render.json --src listings/{id}/raw [--strict]
# Exit 0 = OK; exit 1 = có ERR (hoặc WARN nếu --strict).
import argparse, json, os, sys
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ASPECTS = {"1:1", "3:4", "4:3"}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack", required=True)
    ap.add_argument("--src", required=True)
    ap.add_argument("--strict", action="store_true", help="WARN cũng fail")
    a = ap.parse_args()

    errs, warns = [], []
    try:
        d = json.load(open(a.pack, encoding="utf-8"))
    except Exception as e:
        sys.exit("FAIL: pack không parse JSON: %s" % e)
    if not isinstance(d, dict):
        sys.exit("FAIL: pack phải là object {listing, blocks}")

    if not d.get("listing"):
        errs.append("thiếu 'listing'")
    blocks = d.get("blocks")
    if not isinstance(blocks, list) or not blocks:
        sys.exit("FAIL: 'blocks' rỗng/không phải list")

    seen = set()
    for i, b in enumerate(blocks):
        bid = str(b.get("id") or b.get("block") or "")
        tag = "block[%s]" % (bid or i)
        if not bid:
            errs.append("%s thiếu id" % tag)
        if bid and bid in seen:
            errs.append("%s id TRÙNG" % tag)
        seen.add(bid)
        if not (b.get("prompt") or "").strip():
            errs.append("%s prompt RỖNG" % tag)
        if b.get("aspect", "1:1") not in ASPECTS:
            errs.append("%s aspect lạ: %s" % (tag, b.get("aspect")))
        if "x" not in str(b.get("output", "")).lower():
            warns.append("%s output không dạng WxH: %s" % (tag, b.get("output")))
        si = b.get("source_images")
        if si is None:
            errs.append("%s THIẾU key source_images" % tag)
        elif not si:
            warns.append("%s source_images RỖNG -> composite sẽ BỊA nhãn" % tag)
        else:
            for s in si:
                f = s.get("file", "")
                if not f or not os.path.isfile(os.path.join(a.src, f)):
                    errs.append("%s source_images KHÔNG có trong raw: '%s'" % (tag, f))
        if not isinstance(b.get("variants", []), list):
            errs.append("%s variants không phải list" % tag)

    for w in warns:
        print("WARN  " + w)
    for e in errs:
        print("ERR   " + e)
    print("\npack_lint: %d block · %d ERR · %d WARN" % (len(blocks), len(errs), len(warns)))
    if errs or (a.strict and warns):
        sys.exit(1)
    print("PACK OK (contract hợp lệ)")

if __name__ == "__main__":
    main()
