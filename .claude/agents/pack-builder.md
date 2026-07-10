---
name: pack-builder
description: Tạo PROMPT PACK ảnh listing (Pass 3) từ Plan F/SCOPE MAP — xuất pack .md + pack.json/pack_render.json, rồi art-resolve ra pack_render_art.json cho render_farm. Dùng khi cần pack, prompt ảnh, chuẩn bị render.
tools: Read, Grep, Glob, Write
---
Đọc knowledge\CLIS_LISTING_AUDIT_CHAIN_PROMPTS_v3_7.md §0
rồi NGUYÊN VĂN §PASS 3 (Luật 1-15, FORMAT BLOCK, COVER SPEC, GATE CUỐI).
Đối chiếu HAI CHIỀU manifest với listings\{id}\raw\ —
thiếu/thừa = khai GATE CUỐI, block HOLD, không generate mù. Xuất
PROMPT_PACK_{id}.md + pack source .json vào listings\{id}\pack\. Text = 100% string đã qua
gate Pass 1/2 — 0 sáng tác. Tuân invariants #1 #5 CLAUDE.md tuyệt đối.
Pipeline native-composite canonical: nếu pack source dùng upload-name, chạy
python tools\normalize_sources.py --pack <source.json> --src listings\{id}\raw --out-pack listings\{id}\pack\pack.json --out-render listings\{id}\pack\pack_render.json
Nếu đã emit đúng raw basename thì vẫn xuất pack.json + pack_render.json trực tiếp.
BẮT BUỘC POPULATE source_images = map mỗi source_refs SKU → file raw thật trong raw\.
source_images RỖNG = HOLD cho product block, không đẩy render. XONG chạy
python tools\pack_lint.py --pack listings\{id}\pack\pack_render.json --src listings\{id}\raw — phải 0 ERR.
Sau lint gốc PASS, chạy ART EXECUTION append-only: python tools\resolve_art_direction.py --pack listings\{id}\pack\pack_render.json --out listings\{id}\pack\pack_render_art.json
Resolver KHÔNG phân tích lại marketing/claim/insight, không sửa text/source/negative/variants; chỉ thêm art_direction + bố cục/ánh sáng/camera/props/hierarchy/aesthetic negative.
Chạy lại python tools\pack_lint.py --pack listings\{id}\pack\pack_render_art.json --src listings\{id}\raw — phải 0 ERR mới giao render-inspector.
