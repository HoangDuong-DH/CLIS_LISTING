# FRONT_SWAP_SOP v1.0 — DÁN MẶT HỘP THẬT LÊN ẢNH AI ([FALLBACK-COMPOSITE-FRONT])
# Dùng cho: designer. Input: ảnh AI có tag [FALLBACK-COMPOSITE-FRONT] +
# bộ asset nhãn. Output: ảnh FINAL-candidate → vẫn PHẢI qua Pass 4.
# Mục tiêu: ≤10 phút/ảnh sau khi asset đã chuẩn bị 1 lần.

## CHUẨN BỊ ASSET (làm 1 LẦN per SKU, tái dùng vĩnh viễn)
[ ] Từ ảnh bao bì RAW (manifest R1): crop MẶT TRƯỚC từng hộp, phẳng chính
    diện, xuất PNG nền trong, độ phân giải cao nhất có (≥1200px cạnh dài).
[ ] Crop thêm MẶT BÊN nếu block hay lộ cạnh hộp.
[ ] Đặt tên: {SKU}_front.png / {SKU}_side.png — gom 1 folder ASSET_LABELS.
[ ] (PTS) Lưu mỗi mặt thành Smart Object trong 1 file template — lần sau
    chỉ replace contents.

## QUY TRÌNH PER ẢNH (5 bước)
1. MỞ ảnh AI + mở ảnh RAW nguồn cạnh bên (đối chiếu suốt quá trình).
2. XOÁ vùng chữ/nhãn AI vẽ lỗi trên mặt hộp: Photoshop Generative Fill /
   Canva Magic Eraser — quét vùng mặt in, lệnh xoá về mảng màu trơn.
   KHÔNG cần đẹp — vùng này sắp bị che.
3. DÁN {SKU}_front.png lên đúng hộp: Free Transform / Distort khớp 4 góc
   mặt hộp theo phối cảnh ảnh AI. Sai SKU = lỗi nặng nhất bước này —
   đối chiếu MÀU HỘP với ảnh nguồn (hồng=STN · xanh lá=CGL · xanh ngọc=BO
   · cam=ĐL).
4. GIỮ BÓNG + ÁNH SÁNG của ảnh AI: layer nhãn để blend Multiply hoặc kẹp
   1 layer bóng gốc (duplicate vùng hộp AI, desaturate, mode Multiply,
   opacity 30-60%) đè lên nhãn — nhãn phải ăn cùng chiều sáng với scene,
   không được "dán decal" phẳng lì.
5. SOÁT: zoom 100% từng chữ trên nhãn vừa dán so ảnh RAW (nhãn là crop từ
   RAW nên phải khớp tuyệt đối — lệch nghĩa là dán nhầm file/nhầm SKU).

## LUẬT CỨNG
· Nhãn CHỈ lấy từ crop ảnh RAW manifest — không tự vẽ lại, không lấy từ
  bản AI khác, không "chỉnh cho đẹp hơn" nội dung in.
· Ảnh sau swap ≠ FINAL. Vẫn nộp Pass 4 (char-diff + compliance) như mọi
  ảnh. Không có đường "đẹp >90% thì đẩy thẳng lên sàn".
· Giấy chứng nhận trong ảnh: cùng quy trình — dán SCAN THẬT, không bao giờ
  giữ bản giấy tờ AI vẽ.
· Quá 15 phút chưa khớp phối cảnh → trả block về re-gen (bố cục AI quá
  xéo/che khuất = lỗi bố cục, không phải việc của swap).

## GHI LOG
1 dòng/ảnh vào log listing: {block_id} · SKU đã swap · phút thao tác —
nuôi số liệu quyết định bao giờ đáng build tự động hoá.
