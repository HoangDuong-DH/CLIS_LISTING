# SHOP_PORTFOLIO_MAP — tinhdausachanh.vn (1384398715)
**Pass 0-P · 2026-07-06 · REPORT-ONLY** (verdict = đề xuất; DEMOTE-gom/KILL/giá/bundle/tên = Linh bấm)
Dossier: OBJECTION_LIBRARY v0.5 · Snapshot: corpus Mode-B (45 OWN-PDP) · SKU: 91 (Tự Công Bố)

> **★ CẢNH BÁO DATA:** cả 45 listing `đã bán = 0` trong snapshot, NHƯNG nhiều listing có review 5★ 2025–2026 → **sold = capture-artifact = [THIẾU DATA]**, KHÔNG phải sold thật 0. → traction proxy = **review-count** (chép tin cậy từ review rows). Mọi verdict neo review + token-overlap, KHÔNG neo sold. **KILL = 0** vì không xác minh được sold~0 (điều kiện kép KILL đòi sold~0 ∧ review~0) → mọi ứng viên xoá hạ về DEMOTE, gắn [KILL-cand chờ sold].

---

# ══════ TẦNG 1 — TRANG QUYẾT ĐỊNH ══════

## A. DÒNG DELTA
**HIỆN 45 listing → GIỮ 14 · FIX 9 · RE-AIM 1 · DEMOTE 21 · ĐỀ XUẤT XOÁ 0 · TẠO MỚI 0 → SAU: 45 listing (không xoá cái nào — gom intent, giữ tài sản review).**

Cục diện 1 câu: shop có **45 listing nhưng ~18 intent thật** — 15/18 arena bị tự-đấu, nặng nhất **arena A: 9 listing, trong đó 5 cái sả-chanh gần trùng khít**. Vấn đề = **GOM (de-dup), KHÔNG mở rộng** → CREATE 0. 17/45 vẫn dính ceiling (đã có paste-block title-fix).

## B. NHÓM THEO HÀNH ĐỘNG

### [TẠO MỚI] — 0
Không arena trống. 18/18 use-case dossier đều có ≥1 listing (arena K thuốc-lá do `40662691925` phục vụ). Không đề xuất tạo mới trước khi có telemetry.

### [FIX] — 9 (vào chuỗi 5-pass, xếp priority; sold=THIẾU DATA nên priority = review + compliance)
| P | itemID (rev) | Pool | SỬA GÌ CHÍNH | VÌ SAO |
|---|---|---|---|---|
| P1 | `44412695622` (rev8) | F chăn-ga | trục+title+ảnh, làm hero chăn-ga | rev8 SẠCH, cao thứ 2 shop; thắng cluster F trên cái clean |
| P1b | `40662691925` (rev8) | K thuốc-lá | **focus intent** (đang trải thuốc-lá/xe/quần-áo) | rev8 top traction nhưng 3 arena = loãng; ép về 1 pool thuốc-lá |
| P2 | `41462687178` (rev7) | A sả-chanh | scrub REPEL + title/ảnh, hero sả-chanh | rev7 cao nhất cluster 5-sả-chanh; +compliance gấp |
| P3 | `43662695537` (rev5) | C treo-xe | scrub say-xe + hero form treo-xe | rev5; form treo ≠ xịt = pool riêng hợp lệ |
| P4 | `41412684728` (rev5) | B toilet | scrub ANTIBAC + hero toilet | rev5 cao nhất cluster B(4) |
| P5 | `43462687166` (rev5) | D chó-mèo | title/ảnh, hero chó-mèo | rev5 SẠCH, cao nhất cluster D(3) |
| P6 | `51651925907` (rev5) | G quần-áo | title/ảnh, hero quần-áo | rev5 SẠCH, cao nhất cluster G(2) |
| P7 | `40962687282` (rev1) | L tinh-dầu | hero tinh-dầu nguyên-chất | arena L demand TOP dossier (comp-sold 350k) dù rev thấp |
| P8 | `45101951823` (rev2) | Q yoga-gym | scrub ANTIBAC (compliance-only) | mono owns arena Q; priority thấp |

### [RE-AIM] — 1 (đổi intent-pool surgical, hết tự-đấu)
- `41212695512` (rev2, "Xịt Đuổi Gián Kiến Bếp") → intent "đuổi gián" **cấm bởi ceiling** (NĐ91, không ĐKLH) → intent gốc CHẾT. Re-aim pool sang **"khử mùi nhà bếp"** (title/keyword đã sẵn ở FIX_TITLE). Không đổi ảnh/giá.

### [XOÁ? — chờ Linh bấm] — 0 (điều kiện kép không thoả)
Có 6 ứng viên rev=0 trùng pool hoàn toàn (`40022858643 · 55606478619 · 43911597454 · 45156494860 · 40912691763` + `42312687176`) — NHƯNG **sold=[THIẾU DATA]** nên điều kiện kép (sold~0 ∧ review~0) KHÔNG xác minh được → tất cả để DEMOTE. **Muốn xoá: Linh mở Shopee đọc sold thật từng cái → cái nào sold thật ~0 mới bấm.**

### [DEMOTE] — 21 (để yên, KHÔNG đầu tư, KHÔNG xoá — còn review = tài sản)
Gom về hero cùng pool. Mọi cái +viol vẫn phải áp **title-fix compliance** (floor, từ FIX_TITLE) dù demote.
`24696588191`(r5,A-sả-chanh,+viol) · `47001955216`(r5,+viol) · `40262691989`(r5,+viol) · `41112695391`(r4,+viol) · `52551935117`(r1,A-sả-hoa-hồng,+viol) · `40022858643`(r0,A-máy-lạnh,KILL-cand) · `42762687273`(r3,B-toilet) · `40912687345`(r1,B,+viol) · `55606478619`(r0,B,KILL-cand) · `43911597454`(r0,C-xịt-xe,+viol,KILL-cand) · `40412691766`(r1,D) · `40362691668`(r2,D,+viol) · `44312691702`(r2,E) · `42562691851`(r9,F,+viol PEST,neg4-nhiều-nhất) · `24697474545`(r1,G) · `43512687017`(r1,H) · `45156494860`(r0,I,KILL-cand) · `27539810995`(r1,L) · `41612695517`(r1,L,+viol) · `40912691763`(r0,L,KILL-cand) · `42312687176`(r0,L-tràm-huế,+viol DRUG — **title-fix bắt buộc**)

### [GIỮ] — 14 (đúng pool, sạch, không đụng)
`40112684957`(A-oải-hương) · `55956474740`(A-trà-trắng) · `55754314515`(A-rừng-thông) · `45751946140`(A-máy-lạnh hero) · `26739521587`(C-xịt-xe hero,r3,+viol→title-fix) · `29089810997`(E-giày hero,r3) · `41562692004`(H-tủ-lạnh hero) · `24896347337`(I-mũ-BH hero) · `40462687409`(M-can-5L) · `52451926031`(N-nến) · `42212691708`(O-nước-lau-sàn) · `54452201777`(P-lau-kính) · `42462684944`(R-lau-đa-năng) · `42812684828`(R-rửa-tay-khô)

## C. BẢNG SKU-DIFF
**Không có dòng.** Pass này KHÔNG đề xuất đổi SKU trong combo / bundle / ladder — combo & giá = quyết định Linh (Phase 3 REPORT-ONLY). Thay đổi cấu trúc = ở tầng intent-pool (đã nằm trong nhóm hành động), không phải SKU-trong-listing.

## D. THỨ TỰ THỰC THI (luật tuần tự — KHÔNG big-bang cả shop)
0. **TRƯỚC TIÊN (song song, cheap floor):** áp 17 title-fix compliance (FIX_TITLE file) cho MỌI violator kể cả DEMOTE — rủi ro pháp lý không đợi queue.
1. FIX theo P1→P8, **mỗi listing 1 đợt, đo 7–14 ngày** rồi mới sang cái kế (đo freshness + tránh reset đồng loạt).
2. RE-AIM `41212695512` chèn cùng đợt P-thấp (surgical, nhẹ).
3. DEMOTE: không làm gì (chỉ áp title-fix nếu violator). Để review tự nuôi.
4. Sau đợt telemetry đầu → **re-rank priority** (KHÔNG re-map trừ khi SKU list đổi).

---

# ══════ TẦNG 2 — PHỤ LỤC TRACE ══════

## Phase 1 — COVERAGE MATRIX (arena × listing × verdict)
| Arena (head-term) | #OWN | Self-compete? | Hero (rev) | verdict-split |
|---|---|---|---|---|
| A thơm phòng | 9 | **NẶNG** (5 sả-chanh trùng) | `41462687178` (r7) | 1 FIX · 4 DEMOTE · 3 KEEP(scent riêng) · 1 DEMOTE(sả-hoa-hồng) |
| A-ML máy lạnh | 2 | có | `45751946140` (r1) | 1 KEEP · 1 DEMOTE |
| B toilet | 4 | có | `41412684728` (r5) | 1 FIX · 3 DEMOTE |
| C xe hơi | 4 | có (2 form) | treo `43662695537`(r5)·xịt `26739521587`(r3) | 1 FIX · 1 KEEP · 1 DEMOTE (+K tách ra) |
| D chó mèo | 3 | có | `43462687166` (r5) | 1 FIX · 2 DEMOTE |
| E giày | 2 | có | `29089810997` (r3) | 1 KEEP · 1 DEMOTE |
| F chăn ga/mạt | 2 | có (post-ceiling) | `44412695622` (r8) | 1 FIX · 1 DEMOTE |
| G quần áo | 2 | có | `51651925907` (r5) | 1 FIX · 1 DEMOTE |
| H tủ lạnh | 2 | có | `41562692004` (r1) | 1 KEEP · 1 DEMOTE |
| I mũ bảo hiểm | 2 | có | `24896347337` (r1) | 1 KEEP · 1 DEMOTE |
| J→bếp | 1 | intent chết (ceiling) | — | 1 RE-AIM |
| K thuốc lá | 1 | trải 3 arena | `40662691925` (r8) | 1 FIX (focus) |
| L tinh dầu | 5 | **NẶNG** (4 trùng) | `40962687282` (r1) | 1 FIX · 4 DEMOTE |
| M/N/O/P/Q/R | 1 mỗi | không | mono | 5 KEEP · 1 FIX (Q compliance) |

- **(a) SELF-COMPETITION** (trace token): A/sả-chanh 5 listing token trùng ≥80% ("xịt · thơm · phòng · sả chanh · khử mùi" — sau khi bỏ "đuổi muỗi" bởi ceiling thì **trùng ~100%**) → chia loãng intent+review. L/tinh-dầu 4 listing token trùng ("tinh dầu · nguyên chất · thơm phòng"). Tổng ~9 listing thuộc 2 cluster này = nguồn loãng lớn nhất.
- **(b) ARENA TRỐNG:** 0 (K được `40662691925` phục vụ).
- **(c) LISTING MỒ CÔI:** 0 tuyệt đối (mọi listing own ≥1 intent); nhưng `40662691925` = *multi-intent* (đối lập mồ-côi) → cần focus, không phải bỏ.

## Phase 2 — INTENT-POOL PARTITION (mirror r101)
Mỗi listing GIỮ/FIX được gán đúng 1 pool (bảng Phase 1 hero). Nguyên tắc áp: trong cluster, **cái review cao nhất giữ pool (hero); cái yếu hơn nhường** → DEMOTE (không có sub-intent riêng để re-aim) hoặc RE-AIM (có sub-intent, vd J→bếp). 4 cái sả-chanh + 4 cái tinh-dầu nhường pool = DEMOTE vì **không có sub-intent thật để re-aim** (cùng sản phẩm, cùng mùi, chỉ khác câu chữ) — re-aim sang mùi khác = phải đổi sản phẩm = không hợp lệ.

## Phase 3 — LADDER (REPORT-ONLY, giá = Linh)
Catalog có size-tier sẵn (xịt 100/300/500ml · tinh dầu 8/10/50ml · nến 100/200g · can 5L). Quan sát:
- **ENTRY** = size 100ml (giá hiển thị thấp ~50k ăn CTR search) nên là variant dẫn trong listing hero, KHÔNG tách listing riêng (cùng intent → variant).
- **VOLUME** = 300ml · **HERO-value** = 500ml · **B2B/TAIL** = can 5L (`40462687409`, để riêng, đúng).
- Chưa có **GIFT-SET** — dossier không có arena quà cho ngành này → không đề xuất.
- Combo = VARIANT trong listing (cùng intent), KHÔNG tách listing. Số giá/bundle = Linh.

## Trace số per verdict
Đầy đủ ở FIX-queue (rev cạnh mỗi itemID) + DEMOTE/KEEP list Tầng 1. Review-count = số review chép được (1★+2★+5★) per itemID từ corpus. Token-overlap = so title verbatim vs arena head-term pool. sold **không dùng** (THIẾU DATA).

## ★ EXHAUSTIVE COVERAGE CHECK
45 snapshot = 14 GIỮ + 9 FIX + 1 RE-AIM + 21 DEMOTE = **45** ✓. Mỗi itemID xuất hiện đúng 1 lần trong đúng 1 nhóm Tầng 1. MAP không FAIL.

---
*Artifact local, sống cạnh OBJECTION_LIBRARY. Re-rank sau telemetry, KHÔNG re-map trừ khi SKU list đổi. Verdict phá-hủy (DEMOTE-gom/xoá/giá/combo/tên) = Linh quyết.*
