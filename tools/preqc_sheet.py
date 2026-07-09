# -*- coding: utf-8 -*-
# preqc_sheet.py — sinh CONTACT-SHEET PRE-QC: mỗi ảnh RENDER đặt CẠNH ảnh RAW nguồn của nó
# (side-by-side), để reviewer (Claude vision) so từng cặp — CẤM so trí nhớ (invariant #7).
# Dùng: python tools/preqc_sheet.py [listing_id]   -> listings/{id}/preqc/{id}_{block}_sheet.png
import argparse, json, os, sys
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass
from PIL import Image, ImageDraw

H = r"D:\LISTING AUDIT_FIX\CLIS_LISTING"
PANEL_H = 760
GAP = 12
LABEL_H = 26

def panel(im, label):
    w = max(1, int(im.width * PANEL_H / im.height))
    im2 = im.convert("RGB").resize((w, PANEL_H), Image.LANCZOS)
    canvas = Image.new("RGB", (w, PANEL_H + LABEL_H), (245, 245, 245))
    canvas.paste(im2, (0, LABEL_H))
    d = ImageDraw.Draw(canvas)
    d.text((4, 6), label[:60], fill=(20, 20, 20))
    return canvas

def main():
    listing = sys.argv[1] if len(sys.argv) > 1 else "47001955216"
    Ld = os.path.join(H, "listings", listing)
    pack_path = os.path.join(Ld, "pack", "pack_render.json")
    if not os.path.isfile(pack_path):
        pack_path = os.path.join(Ld, "pack", "pack.json")
    d = json.load(open(pack_path, encoding="utf-8"))
    raw = os.path.join(Ld, "raw")
    # ưu tiên final/ (đã upscale) rồi out/
    for srcdir in (os.path.join(Ld, "final"), os.path.join(Ld, "out")):
        pass
    outdir = os.path.join(Ld, "out"); finaldir = os.path.join(Ld, "final")
    preqc = os.path.join(Ld, "preqc"); os.makedirs(preqc, exist_ok=True)
    n = 0
    for b in d["blocks"]:
        bid = str(b["id"])
        # ảnh render (final ưu tiên, fallback out), variant d1
        rend = None
        for base in (finaldir, outdir):
            for f in sorted(os.listdir(base)) if os.path.isdir(base) else []:
                if f.startswith("%s_%s_d" % (listing, bid)) and f.endswith(".png"):
                    rend = os.path.join(base, f); break
            if rend: break
        if not rend:
            continue
        panels = [panel(Image.open(rend), "RENDER %s" % bid)]
        for s in (b.get("source_images") or []):
            fp = os.path.join(raw, s.get("file", ""))
            if os.path.isfile(fp):
                panels.append(panel(Image.open(fp), "RAW %s" % s.get("file", "")))
        W = sum(p.width for p in panels) + GAP * (len(panels) + 1)
        sheet = Image.new("RGB", (W, PANEL_H + LABEL_H + GAP * 2), (255, 255, 255))
        x = GAP
        for p in panels:
            sheet.paste(p, (x, GAP)); x += p.width + GAP
        outp = os.path.join(preqc, "%s_%s_sheet.png" % (listing, bid))
        sheet.save(outp)
        print("PRE-QC sheet: %s  (render + %d raw)" % (os.path.basename(outp), len(panels) - 1))
        n += 1
    print("\n%d contact-sheet -> preqc/  (mở từng sheet so RENDER vs RAW side-by-side)" % n)

if __name__ == "__main__":
    main()
