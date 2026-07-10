# RENDER PIPELINE — TECHNICAL REVIEW (cho senior dev tham vấn)
# Repo: D:\LISTING AUDIT_FIX\CLIS_LISTING · Ngày: 2026-07-09 · Mục tiêu: sinh bộ ảnh listing Shopee
# (native product + overlay tiếng Việt) hàng loạt cho nhiều listing cùng brand, không giảm chất lượng,
# không vỡ quy trình. Tài liệu này liệt kê WHAT + WHY + TRADEOFF + LIMITATION của từng thay đổi.

---

## 0. BỐI CẢNH & RÀNG BUỘC CỨNG
- **Không có OPENAI_API_KEY.** User dùng gói **ChatGPT Pro** → image gen phải qua **codex CLI**
  (`codex exec` → built-in `image_gen` tool). Đây là ràng buộc chi phối mọi quyết định backend.
- Sinh ảnh = **gpt-image-2** (qua codex, không qua REST API).
- Ảnh phải giữ **sản phẩm thật** (chai + nhãn từ ảnh raw), không được model bịa nhãn/brand.
- Overlay tiếng Việt phải **đúng dấu tuyệt đối**.
- Compliance: listing thực phẩm/chế phẩm có ceiling claim (không đuổi/diệt côn trùng, không diệt khuẩn…).
- Gate người bắt buộc giữ: dry-run → người gõ "chạy thật" → render; qc-judge là gate cuối trước đăng.

---

## 1. BACKEND SINH ẢNH — 3 THẾ HỆ (đây là phần lõi, cần review kỹ nhất)

### 1.1 Text-to-image thuần (bản gốc) — BỎ
- Wrapper `~/.claude/skills/gpt-image-bridge/bin/gpt-image-2` chỉ nhận `"<prompt>" <out> [--size]`,
  **KHÔNG nhận ảnh input**. Verify bằng đọc source wrapper (arg lạ → exit 2).
- Hệ quả: render chỉ từ text → model **bịa chai + nhãn + brand** (đã quan sát: bịa brand "TAM TUỆ",
  "Sả Chanh®", claim "100% Organic"). → KHÔNG dùng được cho ảnh sản phẩm thật.

### 1.2 Code-composite (`tools/gpt-image-2-composite` v1) — BỎ (chất lượng kém)
- codex sinh scene bằng `image_gen` **rồi tự composite ảnh chai raw đè lên bằng code**
  (PowerShell System.Drawing paste). Quan sát trong codex log.
- WHY thử: giữ **nhãn pixel-exact** (paste nguyên ảnh raw).
- TRADEOFF/LIMIT: ảnh **phẳng, cut-out, kém hoà** (perspective/ánh sáng chai ≠ scene). Thua ChatGPT trực tiếp.

### 1.3 Native image-edit (`tools/gpt_image_2_composite.py` HIỆN TẠI) — ĐANG DÙNG
- Ép codex dùng `image_gen` **NATIVE edit-mode**, truyền ảnh raw làm **input image thật qua `codex exec --image`** (y như upload ảnh
  vào ChatGPT rồi bảo tạo). Render **toàn ảnh (chai + scene + text) trong 1 pass native**. Cấm code-paste.
- Cơ chế: worker gọi Python backend `python tools/gpt_image_2_composite.py "<prompt>" <out> --size WxH --input raw1 --input raw2…`
  → script copy input vào workdir tạm → `codex exec --image prod1.png ... -s workspace-write -C <workdir>`
  với prompt bắt image_gen native edit → lấy out.png → copy ra output path. Không phụ thuộc `bash` PATH.
- WHY: chất lượng = **tầm ChatGPT trực tiếp** (hoà, phản chiếu, DoF, sắc nét) — đúng thứ user thấy khi
  đẩy prompt+ảnh thẳng vào ChatGPT.
- **TRADEOFF QUAN TRỌNG (cần senior dev soi):** native edit **RE-RENDER nhãn** → **~90% giống, KHÔNG
  pixel-exact**. Chữ nhỏ/nhãn phức tạp/đa-chai có thể lệch. User đã quyết chấp nhận native as-is; nếu
  cần pixel-exact tuyệt đối (giấy tờ, mã, claim) → phải **front-swap** dán crop nhãn thật (SOP có sẵn).
- Các lever đã thêm vào backend:
  - `QUALITY: quality=high` trong prompt. **LIMIT:** built-in `image_gen` (không API key) **không chắc
    honor param quality tường minh** — quality thật là default của tool (đã cao). "extra high" như API
    param CHỈ có qua CLI `scripts/image_gen.py` + **cần OPENAI_API_KEY** (không dùng).
  - `PRODUCT PROMINENCE`: ép chai to đúng % prompt (fix lỗi "sản phẩm bé", ~30%→~55%).
  - `retry/backoff` khi "model at capacity" (lỗi transient của OpenAI, đã gặp thật).
  - `GIMG_EFFORT` env → `codex exec -c model_reasoning_effort=$GIMG_EFFORT` (hạ effort cho worker nhanh).
    **LIMIT:** key `model_reasoning_effort` **CHƯA verify** bằng `codex exec --help`; chỉ kích khi env set.
  - `GIMG_KEEPLOG` env → giữ codex log để debug (mặc định xoá).

**Câu hỏi cho senior dev (mục 1):** có cách nào ép codex/gpt-image-2 giữ nhãn **pixel-exact** trong native
edit không (mask/inpaint region-lock)? Hoặc có nên tách 2 pass: native scene + deterministic paste nhãn
(PIL warp theo homography) để vừa đẹp vừa exact? codex exec overhead (~50k token, 4-5 phút/ảnh) — có path
gọi image_gen trực tiếp hơn không khi vẫn không có API key?

---

## 2. ORCHESTRATION RENDER — img_loop → render_farm v2

### 2.1 `tools/img_loop_v0_1.py` (giữ, cho single-listing/1 ảnh)
- Đọc pack JSON → build (block × variant) → gọi backend TUẦN TỰ. Có lint (path E/C, thiếu source→HOLD),
  quota-guard, dry-run, idempotent skip-exists. Hợp cho debug 1 ảnh; **không hợp scale**.

### 2.2 `tools/render_farm.py` v0.1 (parallel-only) — BỊ CHÊ, đã nâng
- Chỉ ThreadPool K worker. Senior review (đúng) chỉ ra: **parallel không phải production** — thiếu
  manifest/resume/adaptive/contract.

### 2.3 `tools/render_farm.py` **v2** (production factory) — HIỆN TẠI
Đọc pack (schema img_loop) → **task manifest** → **resumable adaptive pool** → **direct backend call**.
Tính năng:
- **Manifest** (`listings/{id}/render_manifest.json`): per-task `{task_id, listing_id, pack_path,
  prompt_hash, source_hash, output_path, status(pending/running/done/failed), retry_count, error, backend}`.
  Ghi atomic (tmp+os.replace) sau mỗi update, lock thread.
- **Resume**: khởi động load manifest; `is_done` = status==done ∧ output tồn tại ∧ prompt_hash khớp ∧
  source_hash khớp. Crash/mất mạng → chạy lại lệnh = skip done, làm nốt pending/failed.
- **Hash-invalidation**: `source_hash` = sha12 của (size:mtime từng ảnh raw). Đổi ảnh raw → hash đổi →
  task hết "done" → **tự re-render** (đúng case user vừa thay 33 ảnh raw). `prompt_hash` tương tự cho pack đổi.
- **Adaptive concurrency** (`Governor`): kstart=2, kmin=1, kmax=4 (PRIOR). +1 K sau streak 3 success;
  −1 K + backoff (60/180/300s) khi thấy "at capacity/rate-limit/overloaded/429". Lưu `ceiling` = trần
  quan sát. **WHY:** trần rate-limit ChatGPT sub **không biết trước** → phải đo, không hardcode.
- **Dry-run**: sinh manifest (status pending) + in planned backend calls (+N input, hashes), **0 render**.
  → nguồn cho GATE NGƯỜI #2.
- **Multi-listing**: `--listing-dir X` (lặp) hoặc `--jobs jobs.json` (list listing-dir) → 1 queue nuốt
  nhiều listing.
- **Direct backend**: worker gọi thẳng Python backend `tools/gpt_image_2_composite.py …`, KHÔNG qua thêm lớp agent.
- **Safety**: real run tạo `.render.lock`, snapshot backend/pack/farm vào `render_runs/{run_id}`, manifest ghi
  backend_hash/farm_hash/codex_version/input_flag. Subprocess có timeout; DONE chỉ khi output PNG hợp lệ
  và aspect khớp requested size.
- **Worker cơ học**: chỉ đọc task đã compile → gọi backend → lưu. Không tự hiểu lại pack (điều kiện để
  hạ reasoning_effort an toàn).

**Câu hỏi cho senior dev (mục 2):**
- Governor hiện heuristic streak-based; có nên chuyển sang **token-bucket / AIMD** chuẩn hơn? Đo ceiling
  thế nào cho tin cậy khi tín hiệu rate-limit chỉ là chuỗi lỗi text từ codex (không có header 429 chuẩn)?
- Manifest single-file, single-machine (gitignored). Nếu scale đa-máy hoặc chạy nhiều farm song song
  (chung 1 account) → cần **distributed lock / shared ceiling store** (redis?) — hiện chưa có.
- ThreadPool + subprocess (I/O-bound) đủ chưa, hay nên process pool / async?

---

## 3. CONTRACT + VALIDATOR (đóng hình dạng pack)
- **`tools/pack_lint.py`**: validate pack — mỗi block có id (không trùng) · prompt≠rỗng · aspect∈{1:1,3:4,4:3}
  · output WxH · `source_images` (file tồn tại trong raw; RỖNG = WARN vì composite sẽ bịa nhãn) · variants list.
  Exit≠0 nếu ERR. WHY: pack nào vào farm cũng cùng shape, chặn lỗi sớm trước khi tốn render.
- **`source_images`**: pack-builder phải map mỗi `source_refs` SKU → file raw thật (vd R1 "Sả Chanh 500ml"
  → "SẢ CHANH 500ML.png"). Nếu pack source còn upload-name/suffix thì chạy `tools/normalize_sources.py`
  trước lint/render. Đây là input cho native edit.
- **`pack_render.json`**: bản pack 1-variant/block (bộ ảnh chính), tách khỏi pack.json (giữ full variants A/B).
- **`tools/resolve_art_direction.py`**: lớp aesthetic execution append-only. Script đọc `pack_render.json`,
  giữ nguyên nội dung/claim/text/source/negative/variants, infer visual archetype từ prompt đã duyệt
  (premium-clean, problem-solution, sensory-closeup, family-safe, instructional, trust-proof, combo-value,
  range-catalog), rồi xuất `pack_render_art.json` với `art_direction` + đoạn ART DIRECTION trong prompt.
  WHY: user đã chốt não marketing/insight nằm trong pack; Codex chỉ tối ưu bố cục, ánh sáng, camera,
  props, hierarchy, thumbnail readability và aesthetic negative để native edit ra ảnh đẹp hơn.
  SAFETY: `render_farm --listing-dir` chỉ ưu tiên `pack_render_art.json` nếu file này mới bằng/mới hơn
  `pack_render.json`; art pack cũ hơn thì tự quay về pack gốc để tránh render bằng prompt stale.

---

## 4. POST-PROCESS + PRE-QC
- **`tools/upscale_final.py`**: LANCZOS resize ảnh render → đúng `output` spec pack (2000×2000 / 1536×2048)
  → `final/`. **LIMIT:** interpolation, KHÔNG thêm chi tiết thật (gpt-image-2 max ~1536 cạnh dài). Muốn 2000px
  "thật" cần AI super-res — chưa có.
- **`tools/preqc_sheet.py`**: sinh contact-sheet mỗi block = **RENDER cạnh RAW** (side-by-side, labeled)
  → `preqc/`. WHY: PRE-QC phải so với raw thật, cấm so trí nhớ (invariant). Reviewer (Claude vision hoặc
  người) mở sheet chấm từng cặp.
- **`tools/serp_mock.py`** (có sẵn): contact-sheet SERP giả (bìa mình lẫn bìa đối thủ) để chấm CTR-appeal.

---

## 5. SYNC KIẾN TRÚC (bake — để listing sau tự kế thừa)
Đã sửa đồng bộ:
- `knowledge/RENDER_PIPELINE_v1.md` — doc pipeline (contract, manifest, adaptive, gate, giới hạn).
- `agents/source/agents.json` — source of truth agent config; sinh mirror `.claude/agents/*` + `.codex/agents/*`
  bằng `python tools/sync_agent_configs.py`.
- `.claude/agents/render-inspector.md` + `.codex/agents/render-inspector.toml` — bỏ flow text-only cũ →
  pack_lint → resolve_art_direction → pack_lint art → farm dry-run → "chạy thật" → farm adaptive+resume → upscale → preqc_sheet.
- `.claude/agents/pack-builder.md` + `.codex/agents/pack-builder.toml` — bắt buộc populate source_images,
  normalize khi cần, chạy pack_lint 0-ERR.
- `CLAUDE.md` + `AGENTS.md` — trỏ pipeline mới.
- **`knowledge/CLIS_LISTING_AUDIT_CHAIN_PROMPTS_v3_7.md` = BẢN KHOÁ, KHÔNG sửa** (doctrine compliance);
  cơ chế render mới sống ở agent + RENDER_PIPELINE_v1, không đụng chain.

---

## 6. QUY TRÌNH CUỐI (deterministic)
```
listing-auditor → pack-builder (pack + source_images) → pack_lint (contract)
→ resolve_art_direction (aesthetic execution, append-only) → pack_lint art
→ render_farm --dry-run (manifest, 0 render) → NGƯỜI gõ "chạy thật"
→ render_farm (adaptive K + retry + resume, native backend) → upscale_final
→ preqc_sheet → render-inspector PRE-QC → qc-judge (Pass 4) → NGƯỜI đăng
```
Gate giữ nguyên: dry-run+"chạy thật", compliance ceiling, PRE-QC side-by-side, qc PASS mới READY, người đăng.

### 6.1 Operator commands locked
- Visual harness: `python tools\visual_harness.py validate --root knowledge\visual_harness`; `python tools\visual_harness.py intake --root knowledge\visual_harness --record '{...}' --image-root <PATH>`; `python tools\visual_harness.py observe --root knowledge\visual_harness --record '{...}'`; `python tools\visual_harness.py promote --root knowledge\visual_harness --rule-id <RULE_ID> --state ACTIVE --approve-active`.
- Policy: `knowledge\visual_harness\policy.json`; policy states OBSERVED|CANDIDATE|SHADOW|ACTIVE|QUARANTINED; ACTIVE requires --approve-active and human approval.
- Render commands: `python tools\resolve_art_direction.py --pack listings\{id}\pack\pack_render.json --out listings\{id}\pack\pack_render_art.json`; `python tools\pack_lint.py --pack listings\{id}\pack\pack_render_art.json --src listings\{id}\raw`; `python tools\render_farm.py --listing-dir listings\{id} --dry-run`; render true requires exact human phrase "chạy thật"; `python tools\render_farm.py --listing-dir listings\{id} --timeout-sec 1200`; `python tools\upscale_final.py {id}`; `python tools\preqc_sheet.py {id}`.
- QC commands: `python tools\qc_harness.py validate --rubric knowledge\visual_harness\qc_rubric.json`; `python tools\qc_harness.py route --rubric knowledge\visual_harness\qc_rubric.json --findings '{...}' --attempts '{...}' --out listings\{id}\qc\qc_report.json`.
- QC/router contract: one selected remedy, two rerender cap, malformed report = HOLD, classification no crop/warp, prechecks before rerender, run_report.json/manifest provenance. K=1 live pilot gate before parallel Codex production; human posts Shopee only after qc-judge PASS.

---

## 7. GIỚI HẠN & RỦI RO ĐÃ BIẾT (senior dev nên soi)
1. **Nhãn native ~90%, không pixel-exact, non-deterministic** per ảnh. Đa-chai (block 6/11 chai) chưa
   validate chất lượng. → rủi ro compliance nếu chữ/claim trên nhãn bị model đổi. Mitigation: front-swap.
2. **codex exec = orchestrator có overhead + non-deterministic** (agent có thể lệch hành vi). Không có
   path API trực tiếp vì không có key. reasoning_effort=low có thể làm codex bỏ bước — chỉ dùng ở worker cơ học.
3. **`model_reasoning_effort` config key CHƯA verify** — cần `codex exec --help`.
4. **Trần rate-limit ChatGPT sub không rõ** — governor đo bằng heuristic; nhiều farm chung account = chung trần.
5. **Upscale = interpolation**, không phải chi tiết thật.
6. **Manifest single-machine**, không distributed lock đa máy. Single-machine đã có `.render.lock`.
7. **RACE CONDITION đã gặp thật**: sửa backend/pack GIỮA lúc farm đang gọi → hỏng render. Mitigation hiện tại:
   real run snapshot backend/pack/farm + lock; vẫn cấm sửa source vận hành khi farm chạy.
8. **Chi phí**: mỗi ảnh native ~4-5 phút + ~50k codex token (quota ChatGPT). 1 listing ~12 ảnh. Nhiều
   listing = quota nặng; trần là ChatGPT plan, không phải tiền API.
9. **Chưa chạy real end-to-end đủ 12 ảnh với input đúng** — mới validate block 01 (PASS). Pilot chờ "chạy thật".

---

## 8. FILE CẦN REVIEW
```
tools/gpt_image_2_composite.py # backend native edit qua codex exec --image — LÕI, review kỹ mục 1
tools/render_farm.py          # factory v2 — review mục 2 (manifest/governor/resume)
tools/pack_lint.py            # contract validator
tools/normalize_sources.py    # remap upload-name -> raw basename
tools/resolve_art_direction.py # aesthetic resolver: pack_render.json -> pack_render_art.json
tools/sync_agent_configs.py   # sinh .claude + .codex agent configs từ agents/source/agents.json
tools/upscale_final.py        # LANCZOS upscale
tools/preqc_sheet.py          # PRE-QC contact-sheet
tools/img_loop_v0_1.py        # single-render gốc (giữ)
tools/serp_mock.py            # SERP mock
knowledge/RENDER_PIPELINE_v1.md   # doc pipeline
.claude/agents/render-inspector.md, pack-builder.md   # agent đã bake
ledger/LESSON_LEDGER_IMG.md   # nhật ký quyết định + bài học (đọc để hiểu WHY từng bước)
```
Git log (`git log --oneline`) = trace từng thay đổi kèm lý do.
