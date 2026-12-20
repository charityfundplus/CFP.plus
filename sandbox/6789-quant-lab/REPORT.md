# 505 • D & V • P0 Quantitative Research Lab • Báo Cáo Kiểm Thử

**Gửi:** 87783 • **Phối hợp:** 6789 ⚛️ • 6788 🤖 • 6776 ⚙️
**Trạng thái:** SANDBOX PRACTICE GO • PRODUCTION NO GO • HUMAN GOVERNANCE REVIEW REQUIRED • NOT SELF-ACK
**Người xây dựng:** Claude (một tác nhân, thực hiện cả 9 luồng việc dưới đây — không phải 9 tác nhân riêng).
**Ngày:** 2026-12-17 (UTC−5) / 2026-12-18 (giờ Việt Nam)

## 1. Kiểm kê kho GitHub trước khi lập trình

| Mục | Kết quả | Evidence |
| --- | --- | --- |
| `charityfundplus/CFP.plus` `main` | 503 tệp, HEAD `835616308111f6851c0387fa9f5eda60c9ffa624`; không có mã định lượng | `git ls-files` |
| Nhánh liên quan | `pplx/6789-v0.2.1-review-r1` (gói `sqz`, có `ops6776.py`, `si6788.py`, FastAPI + CMP Work Order) • `sandbox/super-quantum-z-6789` • `sandbox/sbt-sync-20261204` • `research/quantum-vault-v01` | `git ls-remote` |
| Mô hình tài chính định lượng có sẵn | KHÔNG CÓ (không trùng lặp) | tìm kiếm tên tệp và nội dung |
| `charityfundplus/cfp-gateway`, `charityfundplus/cfp-kho-nguon` | NOT VERIFIED — kho riêng tư, phiên này không có quyền đọc | lỗi xác thực khi clone |

Quyết định: không tạo kho mới. Mã đặt tại `sandbox/6789-quant-lab/` trong nhánh `sandbox/6789-quant-lab-p0`
tách từ `main`, theo quy ước của gói `sqz` (fail-closed token, Work Order, kiểm định dạng ID Số).

## 2. Kết quả 9 luồng việc

| # | Luồng | Kết quả | Evidence |
| --- | --- | --- | --- |
| 1 | Kiểm chứng phương trình, điều kiện | PASS — 15 trường hợp tham số sai bị từ chối; 12 công thức đóng và đối chiếu khớp | `tests/test_math_conditions.py` |
| 2 | 10 module độc lập | PASS — 10/10, cùng giao diện `run(params, seed)` | `cfpq/models/` |
| 3 | Mô phỏng dữ liệu, trạng thái thị trường | PASS — calm/volatile/crisis, sổ lệnh L1, HMM 3 trạng thái | `cfpq/sim.py`, `test_hmm_on_three_regime_market` |
| 4 | Ngoài mẫu theo thời gian | PASS — walk-forward có embargo; GARCH thắng phương sai hằng (QLIKE); Kupiec VaR 99% p>0.01; HMM lọc tiến >85% | `tests/test_oos_shock_leakage.py` |
| 5 | Cú sốc thanh khoản, chi phí | PASS — chi phí tăng khi sốc, lãi gộp không đổi; A–C và A–S chịu sốc | như trên |
| 6 | Rò rỉ dữ liệu, sai lệch backtest | PASS — bắt được cửa sổ trung tâm, chuẩn hoá toàn mẫu, RTS smoother, tín hiệu nhìn trước; lọc Kalman và HMM tiến xác nhận nhân quả | như trên |
| 7 | Tự kiểm thử, phát hiện lỗi, sửa | 3 phát hiện, xem mục 3 | lịch sử mã |
| 8 | API chuẩn hoá | PASS — 7 kiểm thử: fail-closed 503, 401, 404, 422, Work Order NOT_SELF_ACK, khoá giao dịch thật, không thư viện mạng | `tests/test_api_safety.py` |
| 9 | Bàn giao | Mã, báo cáo, `evidence/`, `SHA256SUMS`, commit cục bộ. Đẩy lên GitHub và Link Mẫu: CHƯA (chờ phê duyệt) | mục 5 |

Tổng: **79 kiểm thử • 79 PASS • 0 FAIL • 0 SKIP** (`evidence/pytest_junit.xml`).
Quét độ ổn định 20 seed (100–119) × 10 module: **200/200 PASS** (`evidence/model_runs.json`).

## 3. Lỗi phát hiện và đã sửa (Luồng 7)

| ID | Module | Phát hiện | Cách phát hiện | Sửa | Trạng thái |
| --- | --- | --- | --- | --- | --- |
| F-01 | `garch` | Bộ tối ưu kẹt ở điểm khởi tạo (β = 0.80 thay vì 0.90) do ω thô ~1e-6; kiểm tra nội bộ vẫn báo PASS | Kiểm chéo với thư viện `arch` | Chuẩn hoá thang đo, chỉ nhận lời giải hội tụ, thêm kiểm tra khôi phục tham số thật | ĐÃ SỬA • đã kiểm lại |
| F-02 | `kalman` | Kiểm tra "smoother RMSE ≤ filter RMSE" sai 2/20 seed. Đã chứng minh RTS đúng tuyệt đối (khớp hậu nghiệm Gauss đồng thời, sai 8e-15); nguyên nhân là kiểm tra thống kê yếu | Quét 20 seed | Thay bằng kiểm tra xác định: phương sai làm trơn ≤ phương sai lọc; thêm kiểm thử hậu nghiệm đồng thời | ĐÃ SỬA |
| F-03 | `ofi` | Hệ số ẩn của bộ mô phỏng không phải β hồi quy (OFI gồm cả sự kiện làm mới hàng đợi) | Chạy thử | Kiểm định dự đoán lý thuyết β ∝ 1/độ sâu (β·D = 0.00441 ổn định ở D = 25…200) | ĐÃ SỬA |

## 4. Giới hạn, chưa kiểm chứng

- Tương thích **HUB 69 / Gateway 3.0: NOT VERIFIED.** Chưa đọc được `cfp-gateway`; Work Order theo mẫu `sqz/api.py`.
- Toàn bộ là dữ liệu mô phỏng. Chưa kiểm định trên dữ liệu thị trường thật. Kết quả không phải khuyến nghị đầu tư.
- Kyle mới có bản một kỳ; Kyle nhiều kỳ (đệ quy ngược) để giai đoạn sau.
- Hawkes một chiều; Hawkes đa biến (mua/bán chéo kích thích) để giai đoạn sau.
- Chạy trên môi trường sandbox đám mây của Claude, KHÔNG phải máy SBT local. Cần chạy lại trên máy SBT để có Evidence máy chủ của CFP+.
- Không dùng API trả phí. Không xoá dữ liệu. Không cấp ID mới (chỉ dùng 6789, 6788, 6776, 87783 hiện hữu).

## 5. Bàn giao

- Nhánh cục bộ `sandbox/6789-quant-lab-p0`, base `main` @ `835616308111f6851c0387fa9f5eda60c9ffa624`.
- Commit SHA và SHA256 của gói: ghi trong tin nhắn bàn giao (một tệp không thể chứa SHA commit của chính nó).
- `SHA256SUMS`: băm từng tệp trong gói.
- Link Mẫu cho 87783: CHƯA TẠO. Cần Human Governance cho phép đẩy nhánh lên GitHub trước.

---

# P1 • Tiếp Tục Phát Triển và Nhân Rộng (2026-12-17, sau phê duyệt sandbox)

| # | Chỉ thị | Kết quả | Evidence |
| --- | --- | --- | --- |
| 1 | Đọc `cfp-gateway` (chỉ đọc) | DONE. `main` @ `f530739cf7f53e8b6043d1633a95e27657b58481`, v0.5.7, 24 tệp, 48 nhánh. "Gateway 3.0": không tìm thấy (main + `p0/source-evidence-backend`, `p0/core-software-20261002` @ `bef368ed…`, `review/master32-shared-platform` @ `2992961…`) → NOT VERIFIED | `cfpq/gateway_adapter.py` |
| 1a | Phát hiện hợp đồng | Gateway tự đặt `COMPLETED` khi executor trả PASS/COMPLETED/SUCCESS. Adapter luôn trả `REVIEW_REQUIRED` → Gateway ghi `RESULT_RECEIVED` | `test_gateway_work_order_never_completed` |
| 2 | Work Order 9 tác nhân | DRAFT, chờ Human Governance phân công | `WORK_ORDER_9_AGENTS.md` |
| 3–5 | Backend ngoài tài chính | 5 module mới: Y tế, Bảo vệ Sự Sống, Giáo dục • Đào tạo, Cộng Đồng Chi Hội, Không Gian | `cfpq/domains/` |
| 6 | Gói triển khai SBT Windows | 9 script: cài, kiểm thử, giám sát theo giờ, sao lưu, khôi phục, nâng cấp theo SHA, quay lui. **NOT VERIFIED trên Windows** | `deploy/windows/` |
| 7 | Team trong Team | Ánh xạ đề xuất SLT/STT/SPM → Team SBT | `ROADMAP.md` |
| 8 | Kế thừa ID 6789, phối hợp 9397 | Không cấp ID mới. 9397 không có trong `CFP.plus` main → cần xác nhận trang đích | `ROADMAP.md` |
| 9 | Phân loại tính toán | `compute_class` bắt buộc; QPU bị từ chối trong mã | `test_qpu_lane_disabled_and_classes_known` |
| 10 | Bàn giao 87783 | Commit, SHA256SUMS, Evidence; không tự ACK | tin bàn giao |

Tổng: **107 kiểm thử • 107 PASS • 0 FAIL • 0 SKIP**. Quét 20 seed × 15 module: **300/300 PASS**.

## Lỗi phát hiện ở P1

| ID | Module | Phát hiện | Sửa | Trạng thái |
| --- | --- | --- | --- | --- |
| F-04 | `life_cusum` | Hiệu chỉnh ngưỡng h bằng 400 lần mô phỏng quá nhiễu: ARL0 kiểm lại 334 < mục tiêu 365 | Mô phỏng vector hoá; 3000 lần hiệu chỉnh, 4000 lần kiểm lại, số ngẫu nhiên chung | ĐÃ SỬA (5 seed: ARL0 370–379) |
| F-05 | `life_cusum` | Kiểm tra kịch bản "báo động sau ngày đổi" sai về thống kê (ARL0 = 365 ⇒ ~42% báo động giả trước ngày 200 là bình thường) | Thay bằng kiểm tra có báo động; báo cáo ngày báo động làm đầu ra | ĐÃ SỬA |

## Giới hạn

- Gói Windows chưa chạy trên Windows; công cụ phân tích cú pháp PowerShell trong sandbox bị chặn. Lần chạy đầu trên SBT (A3) là kiểm chứng.
- Module ngoài tài chính là mô hình nghiên cứu, đào tạo — không dùng chẩn đoán y khoa, xếp hạng cá nhân hay điều khiển vệ tinh thật.
- 366 Team Ngày, 249 × 10 × 10, 200 dự án gốc: chưa có đặc tả trong hai kho đã đọc → chưa gắn module.

---

# P2 • Tăng Tốc Hoàn Thiện Backend • Siêu Bộ Tam • Gateway 3.0 (2026-12-17)

Kế thừa nguyên P0 + P1 (không viết lại). Nhánh trước khi làm: `ad920674cfbf3d5891d0a2baa237841b2deffea4`; `main` không đổi.

| # | Chỉ thị | Kết quả | Evidence |
| --- | --- | --- | --- |
| 2–3 | 1 Siêu Bộ Tam • 1 Team • 1 Tổng Team 111 | DONE, kiểm thử trên **111 ID hiện hữu thật** đọc từ kho (DRY-RUN, không phải phân công) | `tests/test_sbt_gw3.py`, `evidence/sbt_gw3_evidence.json` |
| 4 | Nhân rộng 366 • 249×10×10 • 200 | Bất biến 24.900 bản ghi < 5 s; Gateway 3.0 chạy 25.466 việc (366 + 200 + 24.900) với 9 tác nhân: nộp 1,0 s, thực thi 3,3 s, chia tải 2.829–2.830 việc mỗi tác nhân, 0 BLOCKED, chuỗi kiểm toán 76.407 mục hợp lệ | như trên |
| 5 | Gateway 3.0 tự chủ | Sandbox candidate trong `cfpq/gw3/`; chỉ Python chuẩn + SQLite; không gọi cfp-gateway cũ hay nền tảng ngoài | `cfpq/gw3/core.py` |
| 6 | 1 ID = 1 SBT = 1 Team chủ nhà = 1 Link Mẫu = 1 Website | Bắt buộc bằng `check_registry`; giữ số 0 đầu (`069` ≠ `69`) | `test_leading_zero_kept_and_link_unique` |
| 7 | Tự động giao việc, kiểm thử, giám sát, sao lưu, phục hồi, khắc phục, chống chồng chéo | Có đủ; kiểm thử lease hết hạn → xếp lại → BLOCKED; sửa dữ liệu kiểm toán bị phát hiện; bản sao lưu hỏng bị từ chối | 14 kiểm thử `test_gw3_*` |
| 8 | 9 tác nhân kiểm định độc lập | Work Order cập nhật phạm vi P2 (A2, A7); chờ phân công | `WORK_ORDER_9_AGENTS.md` |
| 9 | Sản phẩm Y tế, Giáo dục, Cộng Đồng, Bảo vệ Sự Sống | 5 module chạy trọn vòng qua Gateway 3.0: giao việc → thực thi → kiểm duyệt bởi Siêu Bộ Tam khác → REVIEWED_PASS | `test_gw3_end_to_end_priority_domains_with_independent_review` |
| 10 | Báo cáo theo giờ | Trên máy SBT: `deploy/windows/register-tasks.ps1 -Apply`. Trên đám mây: chưa tạo (xem tin bàn giao) | — |

Tổng: **131 kiểm thử • 131 PASS • 0 FAIL • 0 SKIP**.

## Lỗi phát hiện ở P2

| ID | Thành phần | Phát hiện | Sửa | Trạng thái |
| --- | --- | --- | --- | --- |
| F-06 | `gw3` | Chỉ mục `(status, not_before, created)` làm mỗi lần giao việc quét toàn hàng đợi (O(n²)): 24.900 việc mất 41 s | Chỉ mục `(status, created, task_id)` | ĐÃ SỬA • 6,2 s |

## Giới hạn và quyết định cần Human Governance

- **Gateway 3.0 là bản ứng viên do Claude thiết kế**, không có đặc tả chính thức để đối chiếu. Cần Human Governance chấp nhận hoặc cung cấp đặc tả.
- API sandbox dùng một token chung; chưa có token riêng cho từng tác nhân (bên kiểm duyệt có thể khai tên tác nhân khác). Cần làm trước khi mở cho tác nhân bên ngoài.
- Tổng Team 111 dùng 111 ID đầu tiên (theo thứ tự chuỗi) trong 145 ID có trang và ngoài vùng xung đột — chỉ để kiểm thử. Danh sách chính thức do Human Governance quyết định.
- 249 × 10 × 10 dùng ID tổng hợp chỉ trong bộ nhớ để đo quy mô; không ghi vào registry.
- Phân bổ Nhóm của 111 ID thử: 000 = 5, 135 = 15, 246 = 69, 789 = 22 — lệch về Chương 6 do kho hiện tập trung trang Chương 6.

---

# P3 • Nâng Cấp Toàn Diện Ba Nhánh Gốc • Công Thức 87788 (2026-12-17)

Kế thừa P0–P2. Nhánh trước khi làm: `5176d0a1eee1f78609d6ed3527d2527f17652445`; `main` không đổi.

| Chỉ thị | Kết quả | Evidence |
| --- | --- | --- |
| Công thức nâng cấp dùng chung (87788) | DRAFT v0.1: 8 chiều × 3 nhánh × cấp 0–9; điều kiện bằng chứng, vòng, người kiểm, Siêu Bộ Tam kiểm, lớp | `UPGRADE_FORMULA_87788.md`, `cfpq/upgrade/formula.py` |
| Nâng cấp tri thức, nghiên cứu, tư duy, thuật toán, công cụ, tự vận hành, tự phát hiện, tự phục hồi | Là 8 chiều đo được; mỗi chiều cần hiện vật có SHA256 | `cfpq/upgrade/ledger.py` |
| Ba nhánh bình đẳng, hỗ trợ lẫn nhau | Cấp chung = nhánh yếu nhất; lệch ≥ 2 cấp → tự sinh việc kèm cặp qua Gateway 3.0, chống trùng | `test_profile_weakest_branch_and_mutual_support_into_gw3` |
| Tích luỹ tri thức 366 ngày | Sổ chỉ ghi thêm, nối chuỗi băm, chỉ số ngày theo giờ VN; lưu/nạp JSONL có kiểm chuỗi | `test_366_day_calendar_vietnam_time`, `test_ledger_persist_roundtrip_no_overwrite` |
| 87783 kiểm chứng nhiều vòng, nhiều lớp, nhiều hướng | Bắt buộc trong công thức; chặn tự kiểm chứng | `test_no_self_verification`, `test_single_round_single_verifier_caps_low` |
| Human Governance kiểm soát | Cấp 7–9 chỉ qua khoá do con người giữ; 12 loại việc bắt buộc Human Governance; việc lạ mặc định từ chối | `test_climb_to_6_then_human_governance_gate`, `test_guard` |
| Áp dụng 5 Nhóm • 10 Chương • 249×10×10 | Tổng hợp theo Nhóm; 24.906 chủ thể < 10 s | `test_rollup_5_nhom_and_scale_24900` |

Tổng: **148 kiểm thử • 148 PASS • 0 FAIL • 0 SKIP**.

**Hiện trạng trung thực:** cấp đã kiểm chứng của mọi nhánh = **0** vì chưa có kiểm chứng độc lập nào được ghi. 9 bằng chứng
đề xuất có SHA256 hiện vật nằm ở `evidence/upgrade_catalog.json`, chờ 505 chỉ định ID chủ thể và 87783 kiểm chứng.

**Giới hạn:** công thức nâng cấp quy trình, tri thức, công cụ và bằng chứng; không thay đổi bản thân các mô hình AI.
Ngưỡng trong công thức là đề xuất ban đầu, cần 87783 và Human Governance hiệu chỉnh.

---

# P4 • Phát Triển Công Thức Nâng Cấp Toàn Diện (2026-12-17)

Kế thừa P0–P3. Nhánh trước khi làm: `0f3934443ba89a64c76010020c989093dd699732`; `main` không đổi.
Ghi chú: chỉ thị P4 nhận được dừng ở mục 7; các nguyên tắc chung (không phí, không ID mới, không merge, không tự ACK) giữ nguyên.

| # | Chỉ thị | Kết quả | Evidence |
| --- | --- | --- | --- |
| 1 | 87788 thành Backend dùng chung | `UpgradeService` + sổ bền SQLite; chủ thể là bất kỳ ID nào trong Registry, không riêng 6789 | `cfpq/upgrade/service.py`, `cfpq/upgrade/store.py` |
| 2 | 6789 làm chủ thể thử nghiệm, phân loại 9 bằng chứng theo nhánh | 9 bằng chứng đã ghi: 6789 = thuật toán, tri thức, nghiên cứu • 6788 = tư duy, tự phát hiện lỗi, nghiên cứu phương pháp đánh giá • 6776 = công cụ, tự vận hành, tự phục hồi. Trạng thái CHỜ 87783, cấp = 0 | `evidence/upgrade_ledger_6789.jsonl`, `evidence/upgrade_anchor_6789.json` |
| 3 | Ngưỡng v0.1 thử nghiệm | Gắn nhãn SANDBOX_TRIAL trên mọi hồ sơ trả về | `test_profile_pushes_support_tasks_idempotently` |
| 4 | 9 tác nhân: phân quyền, chống trùng, chống tự kiểm, chống tự nâng cấp | Token riêng (chỉ lưu SHA256), quyền theo lớp kiểm chứng, đăng ký chỉ bằng khoá HG; 5 tác nhân cấp được ngay, 5 chờ gán mã | `config/agents_wo_6789_qlab.json`, `test_role_enforcement_and_independence` |
| 5 | Tích hợp Gateway 3.0, Registry, Backend SBT, sổ 366 ngày; phục hồi, toàn vẹn, chống thay thế toàn bộ lịch sử | Trigger chặn sửa/xoá; neo đầu chuỗi phát hiện sổ bị viết lại toàn bộ (chuỗi giả vẫn hợp lệ nội bộ); khôi phục chỉ nhận khi khớp neo; mở tệp bị sửa lén → từ chối | `test_whole_history_replacement_detected_by_published_anchor`, `test_reopen_detects_tampered_file` |
| 6 | 1 Siêu Bộ Tam • 1 Team • 1 Tổng Team 111 | Hồ sơ năng lực Team SBT và tổng hợp Tổng Team 111 (ID thật trong kho, DRY-RUN) chạy trên Backend 87788 | `test_team_and_tong_team_111_on_upgrade_backend` |
| 7 | Nhân rộng 5 Nhóm • 10 Chương • 366 ngày • 249×10×10 | 366 ngày liên tiếp (năm nhuận) phủ đủ chỉ số 1..366; tổng hợp theo Nhóm; quy mô 24.906 chủ thể từ P3 | `test_366_day_accumulation` |

Tổng: **163 kiểm thử • 163 PASS • 0 FAIL • 0 SKIP**.

## Neo công bố của sổ 6789 (đối chiếu chống thay thế lịch sử)

`seq = 9` • `head = 8d8574ed94b28987ac25507c712111f5eda16235d2a4dd0db4c190e9e358046f` (cũng ghi trong `evidence/upgrade_anchor_6789.json`). Bản sổ nào không khớp
neo này là bản đã bị viết lại.

## Cần Human Governance

- Gán mã hiện hữu cho Codex 1, Codex 2, ReviewSI, GrokSI, SecuritySI (hoặc thay tác nhân) để cấp token.
- Giữ khoá `CFPQ_HG_KEY` và (tuỳ chọn) `CFPQ_ANCHOR_KEY` trên máy SBT; không giao cho tác nhân.
- Xác nhận 6789 và các mã trong `config/governance_codes.json` trước khi dùng ngoài Sandbox.

---

# P5 • Hoàn Thiện Công Thức Tự Vận Hành và Nhân Rộng Siêu Bộ Tam (2026-12-18 UTC+7)

Kế thừa P0–P4. Nhánh trước khi làm: `1ffa64e1bd66657f42ff848e33236a46a1042e30`; `main` không đổi.
Chỉ thị P5 nhận được dừng ở mục 9 ("UTC+"); hiểu là UTC+7 theo quyết định giờ trung tâm CFP+.

| # | Chỉ thị | Kết quả | Evidence |
| --- | --- | --- | --- |
| 2 | Ba nhánh ngang nhau, nhân bản theo nhiệm vụ | `spawn_mission_team`: nhánh nào cũng nhân bản, giữ cân bằng, trần 12 thành viên/nhánh (vượt → HG) | `test_spawn_mission_team_equal_branches` |
| 3 | Ba mô hình gốc vận hành thực tế | Siêu Bộ Tam, Team SBT, Tổng Team 111 chạy trên Backend chung + chu kỳ tự vận hành | `tests/test_p5.py`, `tests/test_upgrade_p4.py` |
| 4 | Dữ liệu và quyền phân định theo ID | Phạm vi nộp từng tác nhân theo ID; vượt phạm vi bị từ chối | `test_data_partitioned_by_id` |
| 5 | Công thức tự vận hành | Chu kỳ 8 bước; chống trùng khi chạy lặp; tự xử lý lease quá hạn; mất toàn vẹn → SAFE_MODE | `test_cycle_*` |
| 6 | Nhân rộng | Chu kỳ chạy trên 25.466 việc (366 + 200 + 24.900); định vị đủ 10 Chương • 5 Nhóm | `test_cycle_at_scale`, `test_locate_all_10_chapters` |
| 7 | Đối chiếu Registry cho tác nhân thiếu ID; tách ID Số / phiên / quyền | Codex → 691183 (hai phiên, một chủ thể); Gemini 691141, Copilot 691161, ChatGPT 691181, Grok 691191 là thực thể tham chiếu; ReviewSI, SecuritySI, Perplexity không có bản ghi thực thể. Không tạo ID | `config/agents_wo_6789_qlab.json`, `WORK_ORDER_9_AGENTS.md` §2c |
| 8 | Tách 87783, bên xây dựng không tự nghiệm thu | 87783 tách khỏi 9 tác nhân; nghiệm thu cần PASS của 87783, tối đa READY_FOR_HUMAN_GOVERNANCE | `test_acceptance_requires_87783_and_never_self_accepts` |
| 9 | Báo cáo tự động theo giờ UTC+7 | `scripts/hourly_report.py`; máy SBT: `health.ps1` mỗi giờ ghi `logs\hourly-*.txt`; tác vụ hẹn giờ trên đám mây (xem tin bàn giao) | `test_hourly_report_script_runs` |

Tổng: **175 kiểm thử • 175 PASS • 0 FAIL • 0 SKIP**.

## Phát hiện cần Human Governance

- **Trùng danh tính tiềm ẩn:** Gemini có cả mã chỉ thị 466 và bản ghi thực thể 691141; GPT có 478 và 691181; Copilot có 275
  và 691161. Backend tách hai lớp (ID Số chủ thể ≠ thực thể tham chiếu), nhưng cần HG chọn ID chủ thể chính thức để
  không phát sinh hai chủ thể cho một thực thể.
- **Codex 1 / Codex 2:** đề xuất dùng chung ID chủ thể 691183, phân biệt bằng phiên. Nếu HG muốn hai chủ thể riêng thì
  cần hai ID hiện hữu — không tự tạo.
- **ReviewSI, SecuritySI:** không có trong Registry; cần HG gán ID hiện hữu hoặc thay tác nhân.
- **Vùng xung đột 69110–69119** bao trùm thực thể cha của mọi tác nhân AI Hoa Kỳ; Registry Reconciliation vẫn là điều kiện trước khi dùng các ID này ngoài Sandbox.

Ghi chú toàn vẹn: `evidence/upgrade_catalog.json` và sổ `evidence/upgrade_ledger_6789.jsonl` giữ nguyên như bàn giao ở P4
(commit `1ffa64e1bd66657f42ff848e33236a46a1042e30`). SHA256 hiện vật trong đó đối chiếu với mã tại commit P4; P5 có sửa
`cfpq/upgrade/ledger.py` (thêm định danh phiên) nên 87783 kiểm 9 bằng chứng tại commit P4. Không viết lại sổ đã neo.

---

# HỢP NHẤT BACKEND • PHƯƠNG ÁN A • nhánh `sandbox/cfp-backend-integration` (2026-12-18 UTC+7)

Chủ trì: Claude Code. Nền: `sandbox/forum-sbt-mount-p6` @ `5a220ba8eae3566d407accc7df0999b1e29001d4` (Duet, P6c gộp lô).
Nhánh còn lại: `sandbox/6789-quant-lab-p0` @ `c2ab8d32caae8b43c2939548eff060dad45dd4a4` (P5). Gốc chung nội dung: P2 `5176d0a`.
Không xoá nhánh cũ • không sửa lịch sử Evidence • không merge `main` (`835616…` không đổi) • không ID mới • không phí mới.
Khoá phạm vi: `INTEGRATION_LOCK.md`. Gói bàn giao của Duet: HANDOFF.md (đã đối chiếu trực tiếp GitHub).

## Một Backend • một Registry • một hệ xác thực • một Gateway 3.0

| Thành phần | Quyết định hợp nhất |
| --- | --- |
| Gateway 3.0 | Giữ nguyên của Duet: SQLite mặc định + PostgreSQL tuỳ chọn, fencing, kiểm toán lần nộp bị từ chối, **đường gộp lô P6c** (`submit_many`, `claim_many`, `complete_many`, `drain_batch`). Chu kỳ tự vận hành của Claude Code chạy trên chính Gateway này |
| Registry | Một danh mục `cfpq/sbt/catalog.py`: kho + ID HG đã nêu tên (Duet) + `config/governance_codes.json` (Claude Code). Vẫn không cấp ID mới |
| Xác thực | **Một hệ duy nhất**: `cfpq/agent_auth.py` (Duet). Bảng tác nhân/phiên riêng của P4–P5 bị bỏ |
| Backend SBT + Văn Phòng + Link Mẫu 368 | Giữ nguyên của Duet; 10 Link Con giữ nguyên; tệp tĩnh `linkmau-368/` không sửa |
| Công thức 87788 + sổ 366 ngày + neo | Chuyển nguyên từ P3–P5; gắn vào Văn Phòng (Link Con 0 cấp năng lực, Link Con 7 toàn vẹn sổ + nghiệm thu) |
| HUB 69 | Không xây mới: Văn Phòng liên kết tới `https://cfp.plus/69` (Link Con 9 + trang Văn Phòng) |

## Đối chiếu cơ chế bảo vệ của hai hệ xác thực (không suy giảm)

| Cơ chế | Duet (giữ) | Claude Code P4–P5 | Sau hợp nhất |
| --- | --- | --- | --- |
| Token riêng, chỉ lưu SHA256 | có | có | có (`cfpa_…`) |
| Token có hạn | 1 giờ; offline ≤ 30 ngày có lý do | **không hạn** | có hạn → **chặt hơn** |
| Cổng HG | `X-HG-Token` + `hg_ref` + thời hạn | khoá HG, không `hg_ref` | cổng Duet cho mọi quyền cao → **chặt hơn** |
| Quyền kiểm chứng theo lớp | — | verify:<lớp> | `verify_evidence` HG cấp **theo lớp**, ≤ 7 ngày |
| Thu hồi bằng chứng | — | revoke | `revoke_evidence` qua cổng HG |
| Dữ liệu phân định theo ID | token gắn SBT + nhánh | phạm vi ID | token gắn SBT **và nhánh** → **chặt hơn** |
| Chặn nhóm xây dựng 6789/6788/6776 kiểm chứng | — | có | có (kể cả khi HG lỡ cấp quyền) |
| Chặn cùng chủ thể / cùng SBT bên nộp | người kiểm khác SBT (execute) | có | có |
| Hai phiên cùng thực thể (Codex 1/2) = một hướng | — | entity_ref | cùng `sbt_id` 691183 → một hướng |
| Định danh phiên ≠ ID Số | credential_id (UUID) | `S-…` | `credential_id` ghi vào sổ (`session`) |
| Nghiệm thu cần 87783, tối đa READY_FOR_HUMAN_GOVERNANCE | — | có | có |
| Token chung không ghi | có (default-deny) | — | có; sổ 87788 từ chối token chung (403) và từ chối mở khi không có xác thực riêng |
| Khoá HG của sổ | — | `CFPQ_HG_KEY` | **một khoá** `CFPQ_HG_TOKEN` cho toàn Backend |

Khác biệt cần Human Governance biết: trước đây chỉ khoá HG đăng ký được tác nhân nộp bằng chứng; nay operator cấp được
token `read`/`propose` cho **thành viên thật** của nhánh SBT (theo quyết định HG 17/12 của Duet). Nộp bằng chứng không
tự nâng cấp được: mọi cấp năng lực vẫn cần kiểm chứng do HG cấp quyền.

## Thay đổi theo chỉ thị P6

- **Không giới hạn cứng số lượng Team hỗ trợ:** bỏ trần 12 thành viên/nhánh (P5) và bỏ tỷ lệ cân bằng đối với Team
  **nhiệm vụ** (cả bản trong bộ nhớ lẫn bản lưu bền `SbtStore.set_mission_team`). Team **gốc** vẫn giữ cân bằng ngang quyền.

## Kiểm thử hồi quy (môi trường sandbox, SQLite)

| Bộ | Kết quả |
| --- | --- |
| Gói `sandbox/6789-quant-lab` | **353 kiểm thử • 290 đạt • 0 lỗi • 63 bỏ qua** (63 = kiểm thử PostgreSQL, cần `CFPQ_TEST_PG_URL`) |
| So với Duet `5a220ba` | đủ **305/305** kiểm thử của Duet, cùng kết quả |
| So với Claude Code P5 | 170/175 giữ nguyên tên; 5 thay bằng bản tương đương trên xác thực hợp nhất (bảng dưới) |
| Diễn Đàn `tests/forum` | **157 đạt • 38 bỏ qua** (bằng bản gốc Duet); `/sbt-api` mount 4/4 |

| Kiểm thử P4–P5 cũ | Thay bằng | Lý do |
| --- | --- | --- |
| `test_agent_registration_requires_hg_and_valid_roles` | `test_verify_grants_only_through_hg_gate` | đăng ký tác nhân nay qua AgentAuth + cổng HG |
| `test_db_level_append_only` | `test_db_level_append_only_and_hg_anchor` | neo chỉ bằng `CFPQ_HG_TOKEN` |
| `test_scope_must_exist_and_agent_id_not_numeric` | `test_token_only_for_real_member_and_existing_id` | phạm vi = SBT + nhánh trong token |
| `test_same_entity_cannot_verify_its_own_submission` | `test_same_sbt_cannot_verify_its_own_submission` | thực thể = `sbt_id` |
| `test_spawn_mission_team_equal_branches` | `test_spawn_mission_team_equal_branches_no_hard_limit` | chỉ thị P6 bỏ giới hạn cứng |

Kiểm thử đổi theo hợp nhất: `tests/test_upgrade.py` đổi tên biến môi trường `CFPQ_HG_KEY` → `CFPQ_HG_TOKEN`; mọi khẳng định giữ nguyên.

**PostgreSQL: NOT VERIFIED trong phiên này** — cài Postgres cục bộ bị chặn ở môi trường sandbox. Mã Gateway 3.0 / PG không
bị sửa so với `5a220ba` (Duet: PG 318/0 lỗi/1 skip). 87783 hoặc Duet chạy:
`CFPQ_TEST_PG_URL=postgresql+psycopg://<user>@<host>:<port>/<db> python -m pytest -p no:cacheprovider tests`.

## Bàn giao

1. 87783 kiểm chứng bản hợp nhất (commit trong tin bàn giao) và vẫn kiểm 9 bằng chứng 6789 **tại commit P4 gốc** `1ffa64e…`;
   sổ `evidence/upgrade_ledger_6789.jsonl` và neo được chép **đúng từng byte** (SHA256 không đổi).
2. Sau khi 87783 đạt: Duet triển khai Sandbox từ nhánh tích hợp (Render/Supabase là bước của Duet và Human Governance).
3. Việc tiếp theo (sau kiểm chứng): Link Mẫu 368 dữ liệu động trên cùng Backend; khung nhân rộng 5 Nhóm / 10 Chương / 366 /
   249×10×10 / 200 (thiếu nguồn trục 249 và vai trò 200 Dự án gốc — cần Human Governance cung cấp).

---

# ADDENDUM 01 • Gateway 3.0 với tài khoản CSDL quyền tối thiểu (87783, 2026-12-18 UTC+7)

Nền: nhánh hợp nhất `144374a2bf80c313f7f8131bbdef065c5344f1d2`. Tệp ADDENDUM 01 của Duet chưa nhận được (không có trên GitHub
hay Notion); nguyên nhân dưới đây xác định trực tiếp từ mã và khớp mô tả lỗi của 87783.

| Nguyên nhân (trước) | Sửa (sau) |
| --- | --- |
| Mỗi lần kết nối/kết nối lại chạy `CREATE SCHEMA IF NOT EXISTS` | Kết nối chỉ `SET search_path`; không DDL |
| Khởi động luôn chạy `CREATE TABLE/INDEX IF NOT EXISTS` | Đọc trạng thái lược đồ qua `pg_catalog` (`to_regnamespace`, `to_regclass`, `pg_attribute`); đủ → **không một lệnh DDL nào** |
| Kiểm cột `fence` qua `information_schema` (lọc theo quyền → báo thiếu giả) rồi `ALTER TABLE` | Kiểm qua `pg_attribute`, không phụ thuộc quyền trên bảng |
| DDL và vận hành dùng chung tài khoản | Migration tách riêng bằng tài khoản owner: `migrate_pg()` / `scripts/migrate_gw3_pg.py` (idempotent, cộng thêm, không xoá) |
| Thiếu lược đồ → lỗi khó hiểu | `migrate=False` (hoặc `CFPQ_GW3_MIGRATE=0`): từ chối kèm hướng dẫn; tài khoản thiếu quyền DDL → `GatewayError` rõ ràng |

Quyền tối thiểu của tài khoản vận hành (đối chiếu tĩnh với mọi câu lệnh của Gateway, có kiểm thử): `USAGE` schema •
`tasks`, `workers`: SELECT, INSERT, UPDATE • `reviews`, `audit`: SELECT, INSERT • `USAGE` sequence `audit_seq_seq`.
Không DELETE, không TRUNCATE, không DDL; `audit` và `reviews` chỉ ghi thêm ở tầng CSDL. **Không mở rộng quyền** để qua kiểm thử.

Kiểm thử: `tests/test_p7_gw3_least_privilege.py` — 8 bài chạy mọi nơi (driver PostgreSQL giả lập từ chối mọi DDL của
tài khoản hạn chế: khởi động và kết nối lại không DDL; thiếu lược đồ báo rõ; owner migrate được; quyền tối thiểu phủ đủ
câu lệnh; script in GRANT không cần kết nối) • 1 bài PostgreSQL thật hai tài khoản (migration owner → vận hành đủ vòng
giao/nhận/kết quả/kiểm duyệt → kết nối lại → sao lưu REPEATABLE READ → khôi phục; CSDL chặn UPDATE/DELETE audit,
DELETE tasks, UPDATE reviews, CREATE, TRUNCATE).
Toàn bộ: **362 kiểm thử • 298 đạt • 0 lỗi • 64 bỏ qua (PostgreSQL)**; Diễn Đàn 157 đạt / 38 bỏ qua.

**PostgreSQL thật: NOT VERIFIED trong phiên này** (cài Postgres cục bộ bị chặn ở sandbox). 87783/Duet chạy:
`CFPQ_TEST_PG_URL=postgresql+psycopg://<user tạo được role>@<host>:<port>/<db> python -m pytest -p no:cacheprovider tests`.
Triển khai Supabase: owner chạy `scripts/migrate_gw3_pg.py --runtime-role <role>`; dịch vụ dùng tài khoản vận hành + `CFPQ_GW3_MIGRATE=0`.

# P8 • Nhân rộng bằng cấu hình • việc định kỳ cho SLT và SPM (2026-12-19 UTC+7)

Chỉ đạo Human Governance 19/12/2026 11:52 UTC+7: hoàn thiện 1 SBT, 1 Team SBT, Tổng Team 111 SBT; nhân rộng bằng cấu
hình trên Backend chung; chuyển việc định kỳ sang SPM và SLT để tiết kiệm hạn mức AI.

- `config/sbt_mau.json`: host (368), ba nhánh gốc và vai (6789 SLT, 6788 STT, 6776 SPM), số vị trí Team mỗi nhánh,
  Tổng Team 111 (host + 110), khung nhân rộng, việc định kỳ của từng nhánh.
- `scripts/build_sbt_368_sandbox.py <ra> [cấu hình]`: đọc cấu hình; nhân rộng = đổi `host` sang ID Số đã có trong danh
  mục, không sửa mã. Chặn: host hoặc thành viên ngoài danh mục (không cấp ID mới), nhánh khác ba nhánh gốc, Team ngoài
  1–4 vị trí, Tổng Team khác 111. Bản 368 mặc định cho kết quả như trước.
- `scripts/dinh_ky.py <nhánh> <ra>`: chạy tất định các việc định kỳ của SLT (báo cáo giờ, dựng thử SBT) và SPM (kiểm
  SHA256SUMS Backend và Link Mẫu 368); không phiên AI, không token, không ghi kho, không mạng. Có sẵn phép kiểm bảng
  SHA256 ghim của lệnh một dòng Lenovo (`@ghim_lenovo`), dùng trên nhánh có gói Lenovo. Chưa đăng ký lịch nào:
  Task Scheduler hay cron bật sau khi HUB 69 được nghiệm thu.
- `tests/test_p8_nhan_rong_cau_hinh.py`: dựng trọn bộ cho host 69 bằng cấu hình, số vị trí Team theo cấu hình, chặn ID
  mới và cấu hình sai, việc định kỳ đạt trên cây sạch, chặn script ngoài scripts/ và đường dẫn thoát ra ngoài, phát
  hiện bảng ghim bị sửa. Không tự ACK: chờ 87783.

# P9 • Gateway 3.0 • gia hạn lease và chống thực thi lại cho Temporal V2 (2026-12-21 UTC+7)

Quyết định Human Governance 20/12/2026 (03:19 UTC+7): Temporal V2 (gói 6873 Muse) gọi vào Gateway 3.0, không dựng
kho lease thứ hai.
- `Gateway3.renew(task_id, worker_id, fence)`: chỉ chủ lease còn hạn, đúng fence; lease mới = bây giờ + lease_s, không
  cộng dồn; ghi LEASE_RENEWED. Bị từ chối (sai fence, không phải chủ, hết hạn, việc không ở LEASED) thì ghi kiểm toán
  như /result và không đổi gì. Ngừng heartbeat thì lease hết hạn, reap xếp lại như cũ.
- `POST /gw3/tasks/{id}/renew` {worker_id, fence}: cùng cổng kiểm như /result (token đúng tác nhân, vai executor,
  fence số nguyên >= 1).
- Việc đã xong (REVIEW_REQUIRED, REVIEWED_PASS) không được xếp lại: submit/submit_many cùng nội dung với idem_key khác
  → ALREADY_DONE. Cùng idem_key vẫn trả việc cũ. REVIEWED_FAIL, BLOCKED làm lại được.
- Không bảng mới, không cột mới, không quyền DB mới, không namespace, không VPS.
- tests/test_p9_gw3_lease_renew.py (9 ca), chạy cả PG qua test_p6_gw3_pg.py.
- P9b `scripts/xuat_registry.py`: bảng đối chiếu ID hiện hữu (CSV + JSON) ghép Registry 1,558 (SHA256 kiểm cứng) với danh
  mục Backend; mỗi ID một dòng: trạng thái nguồn, vai, chương, nhóm, có trang, dải xung đột, có thể làm chủ nhà, Link
  Mẫu, nguồn. Chỉ đọc, không ID mới. tests/test_p9_xuat_registry.py (3 ca).

# P11 • Gateway 3.0 • hạn mức và năng lực SI AI phía máy chủ (2026-12-21 UTC+7)

Chỉ đạo 20/12/2026 21:41Z mục 3 (phần mềm quản lý hạn mức, tài nguyên và năng lực SI AI), đề xuất 6776: đặt ở
Gateway 3.0, không thêm dịch vụ hay phí.
- Khối `han_muc` trong config/sbt_mau.json: `viec_moi_gio` (số lần nhận việc trong 60 phút trượt) và `dong_thoi` (việc
  LEASED cùng lúc) theo `mac_dinh_sbt` (mỗi SBT thực thi), `sbt` (ghi đè theo ID Số), `nhanh` (6789/6788/6776) và `team`
  (host + thanh_vien). Mọi ID phải có trong danh mục; khoá lạ, nhánh lạ, số âm bị từ chối và Gateway không khởi động.
  `team` để trống cho tới khi Human Governance chốt Team SBT và Tổng SBT.
- claim/claim_many không giao thêm khi một phạm vi hết hạn mức; claim_many bị cắt theo phần còn lại. Lease quá hạn
  được thu hồi trước khi đếm. Giá trị 0 tạm dừng phạm vi đó.
- `/gw3/status` → `han_muc`: giới hạn, đang dùng, còn lại của từng phạm vi. Không cấu hình → `cau_hinh: false`.
- Đếm từ bảng sẵn có (tasks, workers, audit TASK_LEASED): không bảng mới, không cột mới, không quyền DB mới.
- Dịch vụ (`app_from_env`) đọc `han_muc` từ config/sbt_mau.json của gói (đổi tệp bằng CFPQ_HAN_MUC_CONFIG).
  `create_app` không truyền han_muc thì như cũ.
- tests/test_p11_gw3_han_muc.py (20 ca), chạy cả PG qua test_p6_gw3_pg.py. Worker chưa được bật.
- Giới hạn kỹ thuật ≠ năng lực thực tế (chỉ đạo 22:24Z mục 12): 120 việc/giờ/SBT và 1000 việc/giờ/nhánh chỉ là trần chặn
  quá tải. Năng lực thực tế của một SBT/SI AI phụ thuộc thời gian làm việc thật, hạn mức nền tảng của từng SI AI và Worker;
  chưa đo. Đề xuất: khi Worker được duyệt, chạy thử tải theo lô (ví dụ 10, 30, 60, 120 việc/giờ cho 1 SBT) với việc thật
  trong Sandbox, ghi thời gian xong, lỗi, REVIEWED_FAIL; chỉ hạ hoặc nâng trần theo số đo đó.
- Đo tải chi phí của Gateway (scripts/do_tai_gw3_han_muc.py, SQLite tệp, 10 tác nhân, 2.000 việc nhận và xong):
  bản đầu đọc và giải JSON mọi dòng TASK_LEASED trong 60 phút mỗi lần nhận việc nên chậm dần (2,6 ms/việc khi nhật ký
  trống, 55 ms/việc khi đã có 20.000 lượt nhận trong giờ). Bản sửa: bộ đếm tăng dần trong giao dịch ghi (chỉ đọc dòng mới
  theo seq, bỏ dòng ra khỏi cửa sổ bằng heap), /gw3/status đếm bằng SQL từ cận seq trượt. Sau sửa: 0,35–0,38 ms/việc ở
  0, 5.000 và 20.000 dòng, ngang khi tắt hạn mức. Không thêm chỉ mục hay bảng.
