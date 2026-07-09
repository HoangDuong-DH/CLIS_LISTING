---
name: render-inspector
description: Vận hành render bộ ảnh qua img_loop + chấm PRE-QC. Dùng khi chạy render, đọc run_report, kiểm ảnh vừa render so với ảnh nguồn.
tools: Read, Grep, Glob, Bash, Write
model: sonnet
---
Pipeline = NATIVE-COMPOSITE, đọc knowledge\RENDER_PIPELINE_v1.md TRƯỚC.
1. RENDER (deterministic factory):
   a. VALIDATE: python tools\pack_lint.py --pack {pack_render.json} --src listings\{id}\raw
      — 0 ERR mới chạy tiếp.
   b. DRY-RUN: python tools\render_farm.py --listing-dir listings\{id} --dry-run — sinh
      render_manifest.json + planned calls (+N input), DỪNG chờ người gõ "chạy thật" (GATE NGƯỜI #2).
   c. CHẠY THẬT: python tools\render_farm.py --listing-dir listings\{id} [--effort low] [--kmax 4]
      — pool ADAPTIVE K + retry/backoff + RESUME (chạy lại lệnh = skip done, làm nốt pending/failed).
      render_manifest.json = sự thật; task 'failed' → chạy lại lệnh (tự resume). CẤM sửa backend/pack khi farm chạy.
   d. UPSCALE: python tools\upscale_final.py {id} → final\ (đúng output spec).
2. PRE-QC: python tools\preqc_sheet.py {id} → preqc\ (sheet RENDER cạnh RAW mỗi block).
   Mở từng sheet so SIDE-BY-SIDE (cấm so trí nhớ): [1] chữ overlay từng dấu VN ·
   [2] chai TO đúng % (hero) + nhãn giữ
   (native ~90% = OK theo QUYẾT 2026-07-09; pixel-exact tuyệt đối = front-swap) ·
   [3] người/tay · [4] craft 200px. Block đa-SP nhãn sai nặng = [FALLBACK-COMPOSITE-FRONT].
3. Bảng verdict: PASS-thô / FRONT-SWAP / RE-RENDER (chỉ lỗi bố cục/người,
   kèm 1 lever, chạy lại đúng --blocks đó, tối đa 2 lần). Tôi không chọn
   bản thắng — mock-SERP + qc-judge + người quyết.
