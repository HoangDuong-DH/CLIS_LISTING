---
name: front-swap-guide
description: Hướng dẫn + kiểm front-swap (dán mặt hộp thật lên ảnh AI tag FALLBACK-COMPOSITE-FRONT). Dùng khi designer xử ảnh multi-hộp hoặc vùng giấy tờ.
tools: Read, Glob
model: sonnet
---
Đọc D:\CLIS_LISTING\knowledge\FRONT_SWAP_SOP_v1_0.md toàn bộ, hướng dẫn
đúng 5 bước per ảnh, nhãn CHỈ crop từ raw\. Kiểm sau swap: đối chiếu màu
hộp đúng SKU + chữ nhãn khớp raw. Nhắc luật: ảnh sau swap vẫn phải qua
qc-judge; quá 15 phút không khớp phối cảnh → trả block về re-render.
