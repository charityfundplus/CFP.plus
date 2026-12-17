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
