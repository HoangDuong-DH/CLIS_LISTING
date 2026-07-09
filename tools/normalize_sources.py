# -*- coding: utf-8 -*-
# normalize_sources.py — REMAP source_images của pack về đúng TÊN FILE RAW thật + set output.
# WHY: pack-builder có thể emit tên upload gốc (ASCII_SIZE_suffix.jpg / L0_logo.png) khác tên raw
# hiển thị (VIETNAMESE SIZE.png / LOGO_TDSC.png). Match theo key = deaccent+alnum của (scent+size).
# Xuất pack.json (full) + pack_render.json (1 variant/block). Drop ref decorative không có raw.
# Dùng: python tools/normalize_sources.py --pack in.json --src raw --out-pack pack.json --out-render pack_render.json
import argparse, json, os, re, sys, unicodedata
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

def deacc(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")

def alnum(s):
    return re.sub(r"[^A-Z0-9]", "", deacc(s).upper())

def key_raw(fn):                       # "OẢI HƯƠNG 500ML.png" -> "OAIHUONG500ML"
    return alnum(os.path.splitext(fn)[0])

def key_pack(fn):                      # "OAI_HUONG_500ML_toosm1.jpg" -> "OAIHUONG500ML"
    base = deacc(os.path.splitext(fn)[0]).upper()
    m = re.search(r"(\d+)\s*ML", base)
    if m:
        base = base[:m.end()]          # cắt suffix random sau size
    return re.sub(r"[^A-Z0-9]", "", base)

OUT_BY_ASPECT = {"1:1": "2000x2000", "3:4": "1536x2048", "4:3": "2048x1536"}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack", required=True); ap.add_argument("--src", required=True)
    ap.add_argument("--out-pack", required=True); ap.add_argument("--out-render", required=True)
    a = ap.parse_args()

    d = json.load(open(a.pack, encoding="utf-8"))
    raw_files = [f for f in os.listdir(a.src) if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))]
    raw_index = {}
    for f in raw_files:
        raw_index.setdefault(key_raw(f), f)
    logo = next((f for f in raw_files if "logo" in f.lower()), None)

    remapped, dropped, unresolved = 0, [], []
    for b in d.get("blocks", []):
        bid = str(b.get("id"))
        newsi = []
        for s in (b.get("source_images") or []):
            fn = s.get("file", "")
            low = fn.lower()
            if "logo" in low or "l0_" in low:
                if logo:
                    newsi.append({**s, "file": logo}); remapped += 1
                else:
                    dropped.append((bid, fn, "no-logo-in-raw"))
                continue
            k = key_pack(fn)
            if re.search(r"\d+\s*ML", fn) and k in raw_index:
                newsi.append({**s, "file": raw_index[k]}); remapped += 1
            elif not re.search(r"\d+\s*ML", fn):
                dropped.append((bid, fn, "decorative/no-size -> drop"))   # botanical_render...
            else:
                unresolved.append((bid, fn, "product-not-in-raw"))
        b["source_images"] = newsi
        if not b.get("output"):
            b["output"] = OUT_BY_ASPECT.get(b.get("aspect", "1:1"), "2000x2000")

    for bid, fn, why in dropped:
        print("DROP  block[%s] %s (%s)" % (bid, fn, why))
    for bid, fn, why in unresolved:
        print("UNRESOLVED  block[%s] %s (%s) <-- PRODUCT thiếu raw, phải bổ sung ảnh!" % (bid, fn, why))

    json.dump(d, open(a.out_pack, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    # render pack: 1 variant/block
    for b in d.get("blocks", []):
        b["variants"] = [{"delta": "none"}]
    json.dump(d, open(a.out_render, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\nremapped=%d, dropped=%d, unresolved=%d. output set theo aspect." % (remapped, len(dropped), len(unresolved)))
    print("wrote: %s + %s" % (os.path.basename(a.out_pack), os.path.basename(a.out_render)))
    if unresolved:
        sys.exit(2)

if __name__ == "__main__":
    main()
