# RENDER_PIPELINE v1 — NATIVE-COMPOSITE (gpt-image-2 qua codex · ChatGPT sub · KHÔNG API key)
# Chuẩn render MỌI listing từ 2026-07-09. Chain v3.7 = BẢN KHOÁ (doctrine); file này = CƠ CHẾ render.

## NGUYÊN LÝ
- Backend: `tools/gpt-image-2-composite` — codex `image_gen` **NATIVE edit-mode** với ảnh raw làm
  INPUT (như upload ảnh vào ChatGPT rồi tạo). KHÔNG code-paste (composite thủ công cho ảnh phẳng/kém).
  KHÔNG cần OPENAI_API_KEY — chạy trên gói ChatGPT Pro.
- Chất lượng = tầm ChatGPT trực tiếp. "extra high" như API param cần API key (không dùng) →
  built-in native đã đạt chất lượng đó.
- Nhãn: native RE-RENDER (~90% giống, KHÔNG pixel-exact). QUYẾT [2026-07-09 · Linh]: chấp nhận
  native as-is (nới invariant #5/#6 riêng cho vùng label-render). Listing cần pixel-exact tuyệt đối
  → front-swap dán crop nhãn thật (FRONT_SWAP_SOP v1.1).
- PRODUCT PROMINENCE: chai phải TO đúng % prompt (hero, legible @200px) — backend ép, tránh SP bé.

## QUY TRÌNH (per listing)
1. pack-builder: pack.json + **POPULATE source_images** (map source_refs SKU → file raw thật) +
   pack_render.json (1 variant/block cho bộ ảnh chính).
2. Preview: `python tools/img_loop_v0_1.py --pack {pack_render.json} --src listings/{id}/raw
   --out listings/{id}/out --backend-script tools/gpt-image-2-composite --input-flag=--input --dry-run`
   → soát kế hoạch + xác nhận "+N input".
3. GATE NGƯỜI #2: người xem dry-run → gõ "chạy thật".
4. RENDER SONG SONG: `python tools/render_farm.py --pack {pack_render.json} --src ...raw
   --out ...out --backend-script tools/gpt-image-2-composite --workers 3 [--effort low]`
   (pool K worker + retry/backoff; FAIL block nào → chạy lại đúng block đó).
5. UPSCALE: `python tools/upscale_final.py {id}` → final/ đúng output spec (2000x2000 / 1536x2048, LANCZOS).
6. PRE-QC (render-inspector): so final/ vs raw/ — chai TO? nhãn giữ (~90% OK)? chữ đủ dấu? craft? compliance NĐ.
7. qc-judge (Pass 4) trên final/ → NGƯỜI đăng.

## GIỚI HẠN / GATE
- **Trần tốc độ = rate-limit ChatGPT sub.** workers cao quá → "model at capacity" hàng loạt → retry vô ích.
  Khuyến nghị workers **2-4**. Chất lượng ảnh KHÔNG đổi theo workers/effort (chỉ đổi điều phối).
- reasoning_effort thấp (env `GIMG_EFFORT`) = codex nhanh hơn; verify key `model_reasoning_effort` bằng
  `codex exec --help` trước khi tin.
- Render THẬT vẫn GATE NGƯỜI #2 + tốn quota ChatGPT. Gate hữu hạn — không polish vô hạn.
- Block đa-SP (combo/range nhiều chai) = native khó hơn → PRE-QC kỹ, có thể phải re-render riêng.

## TĂNG TỐC ĐA-LISTING (cùng brand)
- 1 session Claude bung nhiều tiến trình render_farm nền song song (KHÔNG giới hạn "1 tab").
- Nhưng CHUNG trần rate-limit ChatGPT → tổng concurrency (mọi farm) vẫn nên ≤ 3-4. Chạy tuần tự
  từng listing với farm nội-listing song song thường an toàn + nhanh hơn là bung nhiều listing cùng lúc.
