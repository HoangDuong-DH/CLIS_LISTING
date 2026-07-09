# serp_mock.py v1.0 — MOCK-SERP contact sheet (PLAYBOOK §4 / chain §10e)
# Muc dich: cham bia TRONG GRID that, khong cham tren nen trang.
# Input:  --ours  folder chua cac variant bia cua minh (png/jpg)
#         --comp  folder chua bia doi thu THAT tu L2 capture (top 5-10)
# Output: 1 sheet per variant cua minh: grid 2 cot x 5 hang @200px tile
#         (mo phong SERP mobile Shopee), bia minh o vi tri NGAU NHIEN,
#         + key.txt ghi vi tri de nguoi cham blind roi moi doi dap an.
# Dung:   python serp_mock.py --ours D:\LISTING_X\bia_variants --comp D:\L2\tra_sam_to_nu --out D:\LISTING_X\mockserp
# Pass 4: dinh kem sheet (KHONG dinh key.txt) -> Opus cham "mat roi vao tile
# nao truoc + bia minh co pop khong" -> doi chieu key sau.

import argparse, os, random, sys
from PIL import Image

TILE = 200      # px per tile ~ thumbnail SERP
COLS = 2        # Shopee mobile = 2 cot
ROWS = 5        # 10 tile = 1 man hinh SERP
GAP  = 6        # khe trang giua tile
EXTS = (".png", ".jpg", ".jpeg", ".webp")

def load_square(path):
    im = Image.open(path).convert("RGB")
    side = min(im.size)
    l = (im.width - side) // 2
    t = (im.height - side) // 2
    return im.crop((l, t, l + side, t + side)).resize((TILE, TILE), Image.LANCZOS)

def list_imgs(folder):
    fs = [os.path.join(folder, f) for f in sorted(os.listdir(folder))
          if f.lower().endswith(EXTS)]
    if not fs:
        sys.exit("FAIL: khong co anh trong " + folder)
    return fs

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ours", required=True)
    ap.add_argument("--comp", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=None,
                    help="seed de tai lap vi tri (mac dinh: ngau nhien)")
    a = ap.parse_args()

    ours = list_imgs(a.ours)
    comp = list_imgs(a.comp)
    need = COLS * ROWS - 1
    if len(comp) < need:
        print("CANH BAO: chi %d bia doi thu (< %d) — grid se lap lai bia, "
              "do tin cay mock giam. Bo sung L2 capture." % (len(comp), need))
    os.makedirs(a.out, exist_ok=True)
    rng = random.Random(a.seed)

    key_lines = []
    W = COLS * TILE + (COLS + 1) * GAP
    H = ROWS * TILE + (ROWS + 1) * GAP

    for op in ours:
        name = os.path.splitext(os.path.basename(op))[0]
        pool = comp[:] if len(comp) >= need else \
               (comp * ((need // len(comp)) + 1))[:need]
        rng.shuffle(pool)
        pos = rng.randrange(COLS * ROWS)          # vi tri bia minh
        tiles = pool[:pos] + [op] + pool[pos:COLS * ROWS - 1]

        sheet = Image.new("RGB", (W, H), (245, 245, 245))
        for i, tp in enumerate(tiles[:COLS * ROWS]):
            r, c = divmod(i, COLS)
            x = GAP + c * (TILE + GAP)
            y = GAP + r * (TILE + GAP)
            sheet.paste(load_square(tp), (x, y))

        outp = os.path.join(a.out, "mockserp_%s.png" % name)
        sheet.save(outp)
        key_lines.append("%s: bia minh o o so %d (hang %d, cot %d)"
                         % (name, pos + 1, pos // COLS + 1, pos % COLS + 1))
        print("OK " + outp)

    with open(os.path.join(a.out, "key.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(key_lines) + "\n")
    print("KEY -> key.txt (nguoi cham blind truoc, doi dap an sau; "
          "KHONG dinh key vao Pass 4)")

if __name__ == "__main__":
    main()
