# FRONT_SWAP_SOP v1.1 — DÁN MẶT SẢN PHẨM THẬT LÊN ẢNH AI ([FALLBACK-COMPOSITE-FRONT])
# Dùng cho: designer. Input: ảnh AI có tag [FALLBACK-COMPOSITE-FRONT] +
# bộ asset nhãn. Output: ảnh FINAL-candidate → vẫn PHẢI qua Pass 4.
# Mục tiêu: ≤10 phút/ảnh sau khi asset đã chuẩn bị 1 lần.
# TRACE v1.0→v1.1 [2026-07-09 · listing 47001955216 · block01-d1]: v1.0 viết
#   cho SKU dạng HỘP phẳng + color-legend 1 catalog cứng (STN/CGL/BO/ĐL). Hệ
#   thống hiện tại = shop bất kỳ (vd tinhdausachanh: 11 chai xịt PET, nhãn
#   CONG, vòi trigger). → v1.1 CATALOG-AGNOSTIC: hộp|chai, phẳng|cong, +xử
#   nắp/vòi, bỏ color-legend hardcode → match nhãn vs source_refs SKU. Bản gốc
#   v1.0 giữ pristine trong _INBOX (BẢN KHOÁ).

## CHUẨN BỊ ASSET (làm 1 LẦN per SKU, tái dùng vĩnh viễn)
[ ] Từ ảnh bao bì RAW (manifest R1): crop MẶT TRƯỚC từng SKU — hộp: mặt phẳng
    chính diện · chai/lọ: dải nhãn chính diện — xuất PNG nền trong, ≥1200px
    cạnh dài.
[ ] Chai/lọ: crop thêm NẮP/VÒI (+ thân lộ) nếu AI hay đổi màu nắp/hardware.
[ ] Crop thêm MẶT BÊN nếu block hay lộ cạnh.
[ ] Đặt tên: {SKU}_front.png / {SKU}_side.png ({SKU} = mã hoặc tên biến thể,
    vd SACHANH_front.png; thêm size nếu nhãn in dung tích: SACHANH_500_front.png)
    — gom 1 folder ASSET_LABELS.
[ ] (PTS) Lưu mỗi mặt thành Smart Object trong 1 file template — lần sau chỉ
    replace contents.

## QUY TRÌNH PER ẢNH (5 bước)
1. MỞ ảnh AI + mở ảnh RAW nguồn cạnh bên (đối chiếu suốt quá trình).
2. XOÁ vùng chữ/nhãn AI vẽ lỗi trên mặt sản phẩm: Photoshop Generative Fill /
   Canva Magic Eraser — quét vùng mặt in, xoá về mảng màu trơn. KHÔNG cần đẹp
   — sắp bị che. NẮP/VÒI/hardware sai màu (vd AI vẽ đen, raw trắng) = cũng
   phải sửa: xoá + dán nắp từ raw, KHÔNG để nguyên nắp AI.
3. DÁN {SKU}_front.png lên đúng sản phẩm khớp phối cảnh ảnh AI:
   · Mặt HỘP phẳng → Free Transform / Distort khớp 4 góc.
   · Nhãn CHAI/lọ CONG → WARP (cylinder), không chỉ Distort — chữ mép nhãn
     phải cong theo thân, không kéo phẳng gây méo/mất dấu.
   Sai SKU = lỗi nặng nhất: đối chiếu NHÃN (tên biến thể + màu nhấn + màu
   liquid/bao bì) vs source_refs.sku của block — KHÔNG dựa color-legend cứng.
4. GIỮ BÓNG + ÁNH SÁNG của ảnh AI: layer nhãn blend Multiply hoặc kẹp 1 layer
   bóng gốc (duplicate vùng sản phẩm AI, desaturate, mode Multiply, opacity
   30-60%) đè lên nhãn — nhãn phải ăn cùng chiều sáng với scene, không được
   "dán decal" phẳng lì.
5. SOÁT: zoom 100% từng chữ trên nhãn vừa dán so ảnh RAW (nhãn là crop từ RAW
   nên phải khớp tuyệt đối — lệch = dán nhầm file/nhầm SKU/nhầm size).

## LUẬT CỨNG
· Nhãn CHỈ lấy từ crop ảnh RAW manifest — không tự vẽ lại, không lấy từ bản
  AI khác, không "chỉnh cho đẹp hơn" nội dung in.
· Nắp/vòi/hardware sai màu vs raw = lỗi truth NHƯ nhãn — phải sửa, không bỏ qua.
· Ảnh sau swap ≠ FINAL. Vẫn nộp Pass 4 (char-diff + compliance) như mọi ảnh.
  Không có đường "đẹp >90% thì đẩy thẳng lên sàn".
· Giấy chứng nhận trong ảnh: cùng quy trình — dán SCAN THẬT, không bao giờ giữ
  bản giấy tờ AI vẽ.
· Quá 15 phút chưa khớp phối cảnh → trả block về re-gen (bố cục AI quá
  xéo/che khuất, HOẶC góc chai ≠ góc asset raw = lỗi bố cục, không phải việc
  của swap). → LEVER pack: render base plate góc CHÍNH DIỆN + nắp đúng màu để
  swap sạch (giảm tải swap, tránh vòng re-gen).

## GHI LOG
1 dòng/ảnh vào log listing: {block_id} · SKU đã swap · phút thao tác — nuôi
số liệu quyết định bao giờ đáng build tự động hoá.
