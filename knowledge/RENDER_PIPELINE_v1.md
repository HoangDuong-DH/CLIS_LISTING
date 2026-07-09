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

## QUY TRÌNH (per listing) — DETERMINISTIC RENDER FACTORY
1. pack-builder: pack.json + **POPULATE source_images** (map source_refs SKU → file raw thật) +
   pack_render.json (1 variant/block cho bộ ảnh chính).
2. VALIDATE CONTRACT: `python tools/pack_lint.py --pack {pack_render.json} --src listings/{id}/raw`
   — 0 ERR mới đi tiếp (source_images resolve, prompt≠rỗng, aspect/output hợp lệ).
3. DRY-RUN (0 render): `python tools/render_farm.py --listing-dir listings/{id} --dry-run`
   → sinh render_manifest.json (task_id/prompt_hash/source_hash/status) + in planned backend calls (+N input).
4. GATE NGƯỜI #2: người xem dry-run → gõ "chạy thật".
5. RENDER THẬT (adaptive + resumable): `python tools/render_farm.py --listing-dir listings/{id}
   [--effort low] [--kmax 4]` → pool ADAPTIVE K (probe kstart..kmax, backoff khi capacity), retry,
   ghi manifest, SKIP done, KHÔNG overwrite. Crash/mất mạng → chạy lại lệnh = RESUME. Đổi ảnh raw →
   source_hash đổi → tự re-render đúng task.
6. UPSCALE: `python tools/upscale_final.py {id}` → final/ đúng output spec (2000x2000 / 1536x2048, LANCZOS).
7. PRE-QC: `python tools/preqc_sheet.py {id}` → preqc/ (contact-sheet RENDER cạnh RAW mỗi block) →
   render-inspector so side-by-side. 8. qc-judge (Pass 4) trên final/. 9. NGƯỜI đăng.

## CONTRACT + MANIFEST (điều kiện production)
- Pack contract (pack_lint): mỗi block có id · prompt≠rỗng · aspect∈{1:1,3:4,4:3} · output WxH ·
  source_images (file tồn tại trong raw; RỖNG = WARN vì composite sẽ bịa nhãn) · variants list.
- Manifest render_manifest.json: per-task {task_id, listing_id, pack_path, prompt_hash, source_hash,
  output_path, status pending/running/done/failed, retry_count, error, backend}. Nguồn RESUME + chống
  overwrite/mất ảnh + tự phát hiện ảnh raw đổi (source_hash) để re-render.
- Đa-listing: `python tools/render_farm.py --jobs jobs.json` (jobs.json = list listing-dir) — 1 queue nuốt nhiều listing.

## ADAPTIVE CONCURRENCY (không hardcode K)
- kstart=2, kmin=1, kmax=4 = PRIOR. Governor: +1 K sau streak success; -1 K + backoff (60/180/300s)
  khi "at capacity". Ceiling K quan sát = TRẦN THẬT account/backend/ngày. Mọi K trước khi đo = PRIOR, không chân lý.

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
