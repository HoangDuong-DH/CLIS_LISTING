# SHOP_PORTFOLIO_MAP — VIEGREEN — v1

> Output **Pass 0-P**. Artifact local, sống cạnh `OBJECTION_LIBRARY_TRA_THAO_MOC_VIEGREEN_v1`.
> **REPORT-ONLY** — verdict phá huỷ (KILL/merge) + giá/bundle/tên = **LINH bấm**. Map chỉ ĐỀ XUẤT, không positioning thay người.
> Re-rank priority sau mỗi đợt telemetry — KHÔNG re-map trừ khi SKU list đổi.

---

## META / INPUT TRACE

| Trường | Giá trị |
|---|---|
| Shop | VIEGREEN · shopId 1384924922 · Shopee Mall · ~2.2k follower · rating 4.9 |
| Trạng thái | **LIVE** — 22 listing active (không phải greenfield). Đây là audit CẤU TRÚC shop đang chạy → feed chain Pass 1. |
| SKU vật lý | **4** (từ SKU sheet): CGL Mộc Sạch · ĐL An Nhiên · STN Nữ Duyên · BO Thanh Nhẹ |
| Listing | 22 = lõi 5 · combo-quantity 4 · combo-mix 6 · combo 3/4-vị 4 · gift 3 |
| Dossier ceiling | **Thực phẩm thường tự công bố** (CONFIRMED từ SKU sheet — xem FLAG). CỘT B (health claim) khoá. |
| **[THIẾU DATA]** | corpus KHÔNG có **sold** per listing → dùng **review count làm proxy sold**. Verdict thiếu số → tự hạ bảo thủ (DEMOTE/KEEP), KHÔNG KILL. |
| Ngày | 2026-07-04 · re-rank sau telemetry |

**NAME-ANCHOR (hoá đơn VAT — bất khả xâm phạm, title phải chứa token):**
`mộc sạch cà gai leo` · `an nhiên đinh lăng` · `nữ duyên sâm tố nữ` · `thanh nhẹ búp ổi` — đều "Viegreen".

**Gross margin (fact từ COGS, TRƯỚC phí sàn/ads/ship/VAT — số giá = LINH):**

| SKU | Giá | COGS | Gross |
|---|---|---|---|
| BO Thanh Nhẹ | 166,999 | 24,948 (14.9%) | 142,051 (**85.1%**) |
| CGL Mộc Sạch | 173,999 | 26,352 (15.1%) | 147,647 (**84.9%**) |
| ĐL An Nhiên | 180,999 | 27,648 (15.3%) | 153,351 (**84.7%**) |
| STN Nữ Duyên | 253,999 | 41,796 (16.5%) | 212,203 (**83.5%**) |

Gross 83–85% → dư địa ladder giá/discount/combo rất rộng. **[THIẾU DATA]** phí sàn/đơn (không có FACT SHEET trong input) → net contribution chưa tính được; số giá cuối = LINH.

---

## ⚠ 2 EMPIRICAL FLAG (cập nhật ngược dossier)

**FLAG 1 — CEILING = thực phẩm thường (confirmed).** Cả 4 SKU "Tự Công Bố + kiểm nghiệm AVATEK 19 tiêu chí". Tự-công-bố = NĐ15 Điều 4 (thực phẩm thường), KHÔNG phải đăng ký TPBVSK (Điều 6). Giấy 19 tiêu chí = chứng từ AN TOÀN (T1), KHÔNG substantiate công dụng (T2). → dossier §0 ceiling từ [đoán-xuống] → **[empirical]**; CỘT B khoá vững.

**FLAG 2 — túi lọc (resolve `[CẦN LINH CONFIRM]` P2 dossier):** STN **CÓ dây** → P2 ownable cho STN. CGL/ĐL/BO **KHÔNG dây** → P2 không ownable cho 3 vị, own review đúng; muốn làm trục = **HAND-fix đổi túi** trước (DATA→HAND, không copy).

---

## PHASE 1 — COVERAGE MATRIX

| Arena (use-case) | SKU đơn (review) | Combo phủ arena |
|---|---|---|
| Sâm tố nữ | 40773165873 (**6×5★**) | STN×2 (1★→5★×1), STN+CGL(5★×3), STN+BO(5★×2), STN+ĐL(0), +3/4-vị |
| Cà gai leo | 44223170062 (**5×5★**) | CGL×2(5★×5), STN+CGL, BO+CGL(5★×1), CGL+ĐL(0), +3/4-vị |
| Búp ổi | 28592667475 (own-review only) | BO×2(5★×1), BO+CGL, STN+BO, ĐL+BO(0), +3/4-vị |
| Đinh lăng | 42823097062 (**1★×1** + 5★×2) | ĐL×2(5★×1), CGL+ĐL, ĐL+BO, STN+ĐL, +3/4-vị |
| Trà thảo mộc (set) | 41924489036 Thảo Mộc Thư Giãn (**0**) | (bản thân là set 4-vị) |
| Gift | — | 27442715893 hộp thiếc(**5★×9**), 43623360037 kẹp gắp(**5★×31**), 41425152282 bình+hộp(0) |

**3 loại lỗ hổng:**

**(a) SELF-COMPETITION — vấn đề cấu trúc lớn nhất.** 4 SKU → 22 listing = over-listing. Hai ổ tự-đấu:

- **Combo-quantity (vị ×2) đấu SKU đơn cùng head-term.** Token title "sâm tố nữ" (STN đơn) trùng pool "sâm tố nữ" (STN×2). Trên Shopee, số lượng đúng ra là **variant trong 1 listing**, không phải listing riêng. Số: STN đơn 6★ vs STN×2 1★ · CGL đơn 5★ vs CGL×2 5★ · ĐL đơn 3-rev vs ĐL×2 1★ · BO đơn vs BO×2 1★. → 4 cặp tự chia intent.
- **Combo-mix + combo 3/4-vị + set (11 listing) đấu nhau ở pool "combo/set trà".** Số: 7/11 = **0 review** (STN+ĐL, CGL+ĐL, ĐL+BO, cả 4 combo 3/4-vị đều 0). Pool "set/combo" bị chẻ thành 11 mảnh, không mảnh nào đủ mạnh own.

**(b) ARENA TRỐNG:** 5 arena sản phẩm đều có listing → không trống. **Gift arena (bán được) = trống một phần**: 3 gift listing hiện là PHỤ KIỆN "không bán" (hộp/bình/kẹp), chưa có **gift-set trà bán được** nhắm occasion (20/10, biếu) — dù dossier §4 xác định gift = purchase-trigger MẠNH (verified từ competitor review). → CREATE candidate.

**(c) LISTING MỒ CÔI (0 review + chưa own intent):** Thảo Mộc Thư Giãn (0), 4 combo 3/4-vị (0), 3 combo-mix 0-rev, bình+hộp gift (0). **[THIẾU DATA sold]** → không đủ điều kiện KILL, hạ DEMOTE.

**⚠ ANOMALY cần Linh clarify:** kẹp gắp trà (43623360037) = **5★×31** — review CAO NHẤT shop — nhưng gắn nhãn "KHÔNG bán". 31 review = có sold thật (hoặc gift-with-purchase). Mâu thuẫn. Dù gì cũng KEEP (tài sản review lớn nhất); Linh xác nhận trạng thái bán.

---

## PHASE 2 — INTENT-POOL PARTITION

Mỗi listing GIỮ = 1 primary pool, 2 listing không trùng pool:

| Listing giữ | Primary pool | Modifier riêng (không đụng listing khác) |
|---|---|---|
| STN đơn | `trà sâm tố nữ` | nữ duyên · kín đáo (đối P8) · túi có dây (đối P2 — ownable) |
| CGL đơn | `trà cà gai leo` | mộc sạch · minh bạch % (đối P5) |
| BO đơn | `trà búp ổi` | thanh nhẹ · thật không độn cỏ ngọt (đối P5) |
| ĐL đơn | `trà đinh lăng` | an nhiên · không caffeine (fact) · chính hãng (đối P9/1★) |
| Thảo Mộc Thư Giãn | `trà thảo mộc` (head chung) | set trải nghiệm 4 vị |

**Combo → KHÔNG được front-load head-term đơn** (nếu không = đấu SKU đơn). RE-AIM sang pool riêng:
- Combo-quantity (vị ×2): pool `mua tiết kiệm / dùng lâu 2 hộp {vị}` — bản chất là quantity-variant.
- Combo-mix / 3-4 vị: pool `combo nhiều vị / thử / quà` — KHÔNG lặp keyword vị đơn.

NAME-ANCHOR mọi listing giữ nguyên bất khả xâm phạm.

---

## PHASE 3 — LADDER PORTFOLIO

| Vai trò | Listing | Ghi chú |
|---|---|---|
| **ENTRY** (giá hiển thị thấp, ăn CTR) | BO Thanh Nhẹ (166,999, thấp nhất) | mồi search |
| **VOLUME** | CGL · ĐL đơn | lõi doanh số |
| **HERO** (AOV/margin cao) | STN Nữ Duyên (gross 212k/hộp) | giá trị/đơn cao nhất |
| **HERO-COMBO** (AOV, gift COGS-arbitrage) | Combo 4 (42374482405) + phụ kiện | phụ kiện COGS thấp nâng AOV |
| **GIFT-SET** (mở intent MỚI → listing riêng) | CREATE: trà + hộp thiếc/bình occasion | dossier gift trigger |
| **TAIL** (demote) | combo-mix/3-4-vị 0-review | giữ không đầu tư |

Quy tắc combo (Phase 3): quà = intent MỚI → **listing riêng**; quantity = cùng intent → **variant**. Số giá/discount = LINH (gross 83–85% cho dư địa rộng, nhưng cần phí sàn để ra net).

---

## PHASE 4 — ACTION MAP

Verdict = 1/6, bảo thủ với tài sản sống. Priority = review-proxy → compliance risk → arena gap. Mọi verdict trích số.

| Listing | Pool gán | Vai | Verdict | Prio | Lý do (số) |
|---|---|---|---|---|---|
| STN đơn `40773165873` | trà sâm tố nữ | HERO | **FIX** (chain 5-pass) | **1** | 6×5★ (mạnh nhất) → lift nhanh nền sẵn; compliance STN cao (P8 + né "nội tiết") |
| CGL đơn `44223170062` | trà cà gai leo | VOLUME | **FIX** | **2** | 5×5★; né "giải độc gan" (CỘT B), trục minh bạch % |
| ĐL đơn `42823097062` | trà đinh lăng | VOLUME | **FIX** | **3** | có **1★ "giả mạo"** live cần chữa (P9 trust proof) + né "an thần/lợi sữa" |
| BO đơn `28592667475` | trà búp ổi | ENTRY | **FIX** | **4** | own-review tự thú (hương giả, túi không dây); né "giảm cân/tiểu đường" |
| Thảo Mộc Thư Giãn `41924489036` | trà thảo mộc | GIFT nền | **RE-AIM** → gift-set | 5 | 0 review, chưa own intent; nền cho CREATE gift |
| CGL×2 `43723171112` | tiết kiệm CGL | VOLUME | **DEMOTE** | 6 | 5★×5 = tài sản, giữ; RE-AIM dài hạn "2 hộp tiết kiệm" tách intent |
| STN+CGL `25847446823` | combo | — | **KEEP/DEMOTE** | 7 | 5★×3 + OWN review tốt; giữ |
| STN+BO `41676723810` | combo | — | **DEMOTE** | 8 | 5★×2 |
| STN×2 `24747358081` | tiết kiệm STN | — | **RE-AIM** | 9 | 5★×1; đổi nhắm quantity, thôi đấu head-term |
| ĐL×2 `41423158417` | tiết kiệm ĐL | — | **RE-AIM** | 10 | 5★×1 |
| BO×2 `41073158093` | tiết kiệm BO | — | **RE-AIM** | 11 | 5★×1 |
| BO+CGL `57754326911` | combo | — | **DEMOTE** | 12 | 5★×1 |
| STN+ĐL `43824114914` | combo | TAIL | **DEMOTE** | 13 | 0 rev · [THIẾU sold] → không KILL |
| CGL+ĐL `28392880544` | combo | TAIL | **DEMOTE** | 13 | 0 rev |
| ĐL+BO `26842912875` | combo | TAIL | **DEMOTE** | 13 | 0 rev |
| STN+BO+CGL `43524121360` | combo 3-vị | TAIL | **DEMOTE** | 14 | 0 rev |
| ĐL+BO+CGL `41624453624` | combo 3-vị | TAIL | **DEMOTE** | 14 | 0 rev |
| STN+ĐL+CGL `43324481580` | combo 3-vị | TAIL | **DEMOTE** | 14 | 0 rev |
| Combo 4 `42374482405` | combo đủ vị | HERO-COMBO | **DEMOTE** (hero candidate) | 14 | 0 rev; giữ làm AOV-driver nếu đẩy |
| Kẹp gắp `43623360037` | phụ kiện | — | **KEEP** + clarify | — | **5★×31** (cao nhất shop); "không bán" mâu thuẫn 31 rev |
| Hộp thiếc `27442715893` | phụ kiện | — | **KEEP** | — | 5★×9 tài sản |
| Bình+hộp `41425152282` | phụ kiện | — | **DEMOTE** | — | 0 rev |

**CREATE:** gift-set trà bán được (SKU nguồn = 4 trà + phụ kiện; pool `quà tặng trà thảo mộc`, occasion 20/10/biếu). → PASS 1-CS. Priority **SAU** 4 lõi (đăng nền trước).

**KILL = 0.** Không listing nào đạt điều kiện kép (sold~0 VÀ review~0 VÀ trùng pool hoàn toàn) với data đủ — sold thiếu → bảo thủ toàn bộ về DEMOTE.

---

## LUẬT TUẦN TỰ — QUEUE (KHÔNG big-bang)

Shop đã 4.9 rating + 22 listing active → **cấm đăng đè/reset 22 listing 1 lượt** (red flag Shopee). Queue tuần tự, mỗi listing đo 7–14 ngày:

**Đợt 1 (4 lõi — nơi review + traffic tập trung):** STN → CGL → ĐL → BO qua chain 5-pass, compliance-safe axis-shift (trục CỘT A dossier, KHÔNG CỘT B).
**Đợt 2:** RE-AIM combo-quantity (STN×2/ĐL×2/BO×2) thôi đấu head-term.
**Đợt 3:** CREATE gift-set + xử Thảo Mộc Thư Giãn.
**Để yên:** toàn bộ DEMOTE (combo-mix/3-4-vị) — còn review = tài sản, không xoá, không đầu tư tới khi telemetry gọi.

---

## SELF-CHECK 3 VÒNG

1. **Verdict KILL/RE-AIM thiếu số → hạ.** ✓ KILL = 0 (sold thiếu, bảo thủ). Mọi RE-AIM/DEMOTE trích review count + [THIẾU sold]. Combo 0-review → DEMOTE không KILL.
2. **Đề xuất positioning/giá thay Linh?** ✓ KHÔNG. Giá = fact gross margin (không đặt giá mới). Bundle/tên/số giá = LINH. Trục listing = ứng viên từ dossier, Linh chốt lúc Pass 1.
3. **Đòi restructure big-bang?** ✓ KHÔNG. Ép về queue 3 đợt tuần tự, cấm đè 22 listing 1 lượt.
