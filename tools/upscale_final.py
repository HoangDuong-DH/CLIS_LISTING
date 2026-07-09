# -*- coding: utf-8 -*-
# upscale_final.py — nâng ảnh render out/ lên đúng 'output' spec mỗi block (LANCZOS) -> final/
# Dùng: python tools/upscale_final.py [listing_id]   (mặc định 47001955216)
# Đọc pack.json để lấy output size từng block (vd 2000x2000 / 1536x2048).
import json, os, sys
from PIL import Image

H = r"D:\LISTING AUDIT_FIX\CLIS_LISTING"
listing = sys.argv[1] if len(sys.argv) > 1 else "47001955216"
pack = json.load(open(os.path.join(H, "listings", listing, "pack", "pack.json"), encoding="utf-8"))
outdir   = os.path.join(H, "listings", listing, "out")
finaldir = os.path.join(H, "listings", listing, "final")
os.makedirs(finaldir, exist_ok=True)

def parse_size(s):
    w, h = s.lower().replace(" ", "").split("x")
    return (int(w), int(h))

sizemap = {str(b["id"]): parse_size(b.get("output", "2000x2000")) for b in pack["blocks"]}
n = 0
for f in sorted(os.listdir(outdir)):
    if not f.endswith(".png"):
        continue
    parts = f[:-4].split("_")            # {listing}_{block}_d{n}
    if len(parts) < 3 or parts[0] != listing or parts[1] not in sizemap:
        continue
    tgt = sizemap[parts[1]]
    im = Image.open(os.path.join(outdir, f)).convert("RGB")
    up = im.resize(tgt, Image.LANCZOS)
    up.save(os.path.join(finaldir, f), "PNG")
    print("%-30s %s -> %s" % (f, im.size, tgt))
    n += 1
print("upscaled %d -> final/  (LANCZOS interpolation; note: adds pixels, not true detail)" % n)
