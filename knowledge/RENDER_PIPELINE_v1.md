# RENDER_PIPELINE v1 — NATIVE-COMPOSITE (gpt-image-2 qua codex · ChatGPT sub · KHÔNG API key)
# Chuẩn render MỌI listing từ 2026-07-09. Chain v3.7 = BẢN KHOÁ (doctrine); file này = CƠ CHẾ render.

## NGUYÊN LÝ
- Backend: `tools/gpt_image_2_composite.py` — gọi `codex exec --image <raw>` để codex `image_gen`
  chạy **NATIVE edit-mode** với ảnh raw làm INPUT thật (như upload ảnh vào ChatGPT rồi tạo).
  KHÔNG code-paste (composite thủ công cho ảnh phẳng/kém).
  KHÔNG cần OPENAI_API_KEY — chạy trên gói ChatGPT Pro.
- Chất lượng = tầm ChatGPT trực tiếp. "extra high" như API param cần API key (không dùng) →
  built-in native đã đạt chất lượng đó.
- Nhãn: native rerender (~90% giống, KHÔNG pixel-exact). QUYẾT [2026-07-09 · Linh]: chấp nhận
  native as-is (nới invariant #5/#6 riêng cho vùng label-render). Listing cần pixel-exact tuyệt đối
  → front-swap dán crop nhãn thật (FRONT_SWAP_SOP v1.1).
- PRODUCT PROMINENCE: chai phải TO đúng % prompt (hero, legible @200px) — backend ép, tránh SP bé.
- SPEED/QUALITY CONTRACT: backend mặc định **single-pass** (`--single-pass`) để Codex gọi đúng 1 lần image_gen,
  không tự critique/regenerate. Farm là tầng duy nhất quản retry/manifest. Self-review chậm (`--allow-self-review`)
  chỉ dùng cho rerender lẻ, không dùng batch mặc định.
- CONCURRENCY CONTRACT: `codex exec` native image jobs are **serialized by default** (effective K=1) because concurrent
  Codex sessions can race on global generated-image artifacts and copy the wrong image into another block. `--kmax`
  remains accepted, but parallel Codex requires explicit `--allow-parallel-codex` and must not be used until artifact
  isolation is proven on that host.

## OPERATOR COMMANDS — CANONICAL
- Visual harness source root = `knowledge\visual_harness`; policy source = `knowledge\visual_harness\policy.json`.
- Validate visual harness: `python tools\visual_harness.py validate --root knowledge\visual_harness`.
- Intake exemplar: `python tools\visual_harness.py intake --root knowledge\visual_harness --record '{...}' --image-root <PATH>`.
- Observe lesson: `python tools\visual_harness.py observe --root knowledge\visual_harness --record '{...}'`.
- Promote/activate policy: `python tools\visual_harness.py promote --root knowledge\visual_harness --rule-id <RULE_ID> --state ACTIVE --approve-active`.
- Policy states OBSERVED|CANDIDATE|SHADOW|ACTIVE|QUARANTINED; precedence is explicit state + selector match + conflict check. ACTIVE requires --approve-active and human approval; no bypass of evidence/transition rules.
- Shadow learning async: intake/observe/propose may happen outside the render gate. Production resolver reads local ACTIVE policy only and makes no image/LLM call.
- Resolve local policy: `python tools\resolve_art_direction.py --pack listings\{id}\pack\pack_render.json --out listings\{id}\pack\pack_render_art.json`.
- Lint art pack: `python tools\pack_lint.py --pack listings\{id}\pack\pack_render_art.json --src listings\{id}\raw`.
- Dry-run gate: `python tools\render_farm.py --listing-dir listings\{id} --dry-run` writes `render_manifest.json`; render true requires exact human phrase "chạy thật".
- Render true: `python tools\render_farm.py --listing-dir listings\{id} --timeout-sec 1200`; run provenance includes `run_report.json` where available plus manifest/task hashes.
- Export and PRE-QC: `python tools\upscale_final.py {id}` then `python tools\preqc_sheet.py {id}`.
- QC validate: `python tools\qc_harness.py validate --rubric knowledge\visual_harness\qc_rubric.json`.
- QC route: `python tools\qc_harness.py route --rubric knowledge\visual_harness\qc_rubric.json --findings '{...}' --attempts '{...}' --out listings\{id}\qc\qc_report.json`.
- QC contract: one selected remedy only, fixed remedy taxonomy, one-action QC/two cap, malformed report = HOLD, prechecks before rerender, final qc uses `tools\qc_harness.py` output and qc-judge PASS before posting.
- Classification no crop/warp: classification/view changes cannot crop, warp, or fabricate product/label source truth.
- K=1 live pilot gate: default Codex native stays serialized until a human-gated parallel pilot proves per-session artifact isolation.
- Human gates unchanged: policy ACTIVE approval is human gated; render true requires "chạy thật"; human posts Shopee only after qc-judge PASS.

## QUY TRÌNH (per listing) — DETERMINISTIC RENDER FACTORY
1. pack-builder: pack source + **POPULATE source_images** (map source_refs SKU → file raw thật).
   Nếu source dùng upload-name/suffix, chạy `tools/normalize_sources.py` để xuất pack.json +
   pack_render.json (1 variant/block cho bộ ảnh chính).
2. VALIDATE CONTRACT GỐC: `python tools/pack_lint.py --pack {pack_render.json} --src listings/{id}/raw`
   — 0 ERR mới đi tiếp (source_images resolve, prompt≠rỗng, aspect/output hợp lệ).
3. ART-DIRECTION RESOLVE: `python tools/resolve_art_direction.py --pack listings/{id}/pack/pack_render.json --out listings/{id}/pack/pack_render_art.json`
   → thêm lớp đạo diễn hình ảnh append-only: archetype, mood, composition priority, aesthetic negative, risk_level.
   KHÔNG sửa claim/text/source_images/variants/negative. Sau đó lint lại:
   `python tools/pack_lint.py --pack listings/{id}/pack/pack_render_art.json --src listings/{id}/raw`.
4. DRY-RUN (0 render): `python tools/render_farm.py --listing-dir listings/{id} --dry-run`
   → sinh render_manifest.json (task_id/prompt_hash/source_hash/status) + in planned backend calls (+N input).
   `render_farm --listing-dir` tự ưu tiên `pack_render_art.json` nếu file này mới bằng/mới hơn `pack_render.json`;
   nếu art pack cũ hơn, tự quay về pack gốc để tránh prompt stale.
5. GATE NGƯỜI #2: người xem dry-run → gõ "chạy thật".
6. RENDER THẬT (serialized native + resumable): `python tools/render_farm.py --listing-dir listings/{id}
   [--effort low] [--timeout-sec 1200]` → Codex native K=1 mặc định, retry,
   ghi manifest, SKIP done, KHÔNG overwrite. Farm tạo `.render.lock`, snapshot backend/pack/farm vào
   `render_runs/{run_id}`, ghi backend_hash/farm_hash/codex_version/input_flag. Crash/mất mạng →
   chạy lại lệnh = RESUME. Đổi ảnh raw → source_hash đổi → tự re-render đúng task.
   Rerender lẻ sau QC: `python tools/render_farm.py --listing-dir listings/{id} --blocks '02,03' --force`.
7. UPSCALE/EXPORT: `python tools/upscale_final.py {id}` → `final/` PNG audit + `final_jpg/` JPG upload đúng C4:
   bìa 2000x2000 / gallery 1536x2048 / `section=phanloai` 800x800, JPG q85 target <2MB.
   Upscaler ghi atomic temp→replace để PRE-QC/export không đọc trúng file đang ghi.
8. PRE-QC: `python tools/preqc_sheet.py {id}` → preqc/ (contact-sheet RENDER cạnh RAW mỗi block, dùng PNG audit) →
   render-inspector so side-by-side. Emit `preqc/preqc_report.json` with readiness + draft findings.
   PRE-QC readiness status only READY_FOR_QC|HOLD; selected_remedy only HOLD|RENDER|FRONT_SWAP|TYPESET|PASS|BACKLOG|NOT_POSTABLE.
   malformed machine report -> HOLD.
   machine prechecks before rerender: final/raw file existence, aspect/output, manifest status/hash, source match, and text/OCR where available.
   bounded action: pick one highest-severity unresolved reason/root lever, rerender only the exact blocks with
   `python tools/render_farm.py --listing-dir listings/{id} --blocks '02,03' --force`, max two rerenders per block/stage.
   `TIER3_WISH` = PASS/backlog, not block. shadow learning async: lessons/backlog update outside critical path, never before verdict.
9. qc-judge (Pass 4) input surface exactly five sources only: final images; raw sources; approved pack; resolved intent/qc_focus; canonical qc_rubric.
   Explicitly no render history, PRE-QC verdict/commentary, or paraphrased context.
   Emit `qc/qc_report.json` plus concise human verdict. qc-judge top-level verdict only PASS|HOLD|NOT_POSTABLE.
   selected_remedy only HOLD|RENDER|FRONT_SWAP|TYPESET|PASS|BACKLOG|NOT_POSTABLE. Ordered R0-R5; truth/compliance/text kill precedence.
10. NGƯỜI đăng.

## INTENT-AWARE QC LATENCY CONTRACT
- one QC per stage: render-inspector owns PRE-QC readiness/draft after upscale; qc-judge owns final PASS/HOLD after final assets exist.
- machine prechecks before rerender always run before expensive visual/LLM judgment; obvious CODE/DATA/HAND/TEMPLATE failures stop there.
- shadow learning async means visual lessons, TIER3_WISH backlog, and rubric proposals never add latency to the production gate.
- bounded action means one selected remedy, fixed remedy taxonomy, two rerender cap, malformed machine report -> HOLD, and no custom LLM remedy.
- Human gates unchanged: dry-run still requires "chạy thật"; posting still requires NGƯỜI after qc-judge PASS toàn bộ.

## CONTRACT + MANIFEST (điều kiện production)
- Pack contract (pack_lint): mỗi block có id · prompt≠rỗng · aspect∈{1:1,3:4,4:3} · output WxH ·
  source_images file tồn tại trong raw; RỖNG = ERR mặc định cho product block (chỉ `--allow-empty-source`
  cho decorative/đã duyệt) · variants list.
- Art contract (`resolve_art_direction.py`): chỉ được append `art_direction` + đoạn `ART DIRECTION` vào prompt.
  Các field marketing/logic bị khóa gồm id, aspect, output, source_images, variants, negative, text trong prompt gốc.
  Archetype hiện có: premium-clean, problem-solution, sensory-closeup, family-safe, instructional, trust-proof,
  combo-value, range-catalog.
- Manifest render_manifest.json: per-task {task_id, listing_id, pack_path, prompt_hash, source_hash,
  output_path, status pending/running/done/failed, retry_count, error, backend}. Nguồn RESUME + chống
  overwrite/mất ảnh + tự phát hiện ảnh raw đổi (source_hash) để re-render.
- Output DONE chỉ khi backend exit 0 và output là PNG hợp lệ, aspect khớp requested size. File temp được
  atomic rename sang output sau khi validate.
- Timeout/retry ownership: farm default `--retries 2 --timeout-sec 1200`, truyền xuống backend
  `--backend-timeout-sec` mặc định cap 900s + `--backend-retries 1`. Tránh xung đột kiểu farm kill backend
  giữa retry ẩn và để manifest/log mù.
- Đa-listing: `python tools/render_farm.py --jobs jobs.json` (jobs.json = list listing-dir) — 1 queue nuốt nhiều listing.

## ADAPTIVE CONCURRENCY (không hardcode K)
- Native Codex backend default = **effective K=1** để chống race artifact. `kstart/kmax` chỉ có hiệu lực khi chạy
  `--allow-parallel-codex`; flag này là experimental, không dùng batch production cho tới khi có bằng chứng isolation.
- Với backend khác không dùng global Codex generated-images, kstart=2/kmin=1/kmax=4 vẫn là PRIOR. Governor: +1 K sau
  streak success; -1 K + backoff (60/180/300s) khi "at capacity". Ceiling K quan sát = TRẦN THẬT account/backend/ngày.
- Simulation PASS in unit tests proves only contract-level sidecar/task ownership assertions for the harness. It does
  **not** prove the global Codex generated store is session-isolated, and it does **not** authorize default `K>1`.
  `K=1` remains mandatory until a live human-gated pilot runs at least two simultaneous distinct prompts/sources,
  verifies each output + sidecar + task hash belongs to its own task at the per-session root, clears PRE-QC, and only
  then proposes an explicit policy change for the default.

## GIỚI HẠN / GATE
- **Trần tốc độ = rate-limit ChatGPT sub.** workers cao quá → "model at capacity" hàng loạt → retry vô ích.
  Khuyến nghị workers **2-4**. Chất lượng ảnh KHÔNG đổi theo workers/effort (chỉ đổi điều phối).
- reasoning_effort thấp (env `GIMG_EFFORT`) = codex nhanh hơn; verify key `model_reasoning_effort` bằng
  `codex exec --help` trước khi tin.
- `.render.lock` có PID. Nếu farm cũ chết và PID không còn tồn tại, run mới tự dọn stale lock rồi RESUME;
  nếu PID còn sống thì giữ lock, không chạy đè.
- Render THẬT vẫn GATE NGƯỜI #2 + tốn quota ChatGPT. Gate hữu hạn — không polish vô hạn.
- Block đa-SP (combo/range nhiều chai) = native khó hơn → PRE-QC kỹ, có thể phải re-render riêng.

## TĂNG TỐC ĐA-LISTING (cùng brand)
- 1 session Claude bung nhiều tiến trình render_farm nền song song (KHÔNG giới hạn "1 tab").
- Nhưng CHUNG trần rate-limit ChatGPT → tổng concurrency (mọi farm) vẫn nên ≤ 3-4. Chạy tuần tự
  từng listing với farm nội-listing song song thường an toàn + nhanh hơn là bung nhiều listing cùng lúc.
