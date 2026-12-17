# Lộ Trình Nghiên Cứu • Backend Tính Toán & Mô Phỏng Dùng Chung CFP+ (đề xuất, chờ Human Governance)

## Phân loại năng lực tính toán (bắt buộc trên mọi kết quả: trường `compute_class`)

| Lớp | Nghĩa | Trạng thái trong gói này |
| --- | --- | --- |
| `CLASSICAL` | Thuật toán cổ điển trên CPU/GPU | 15/15 module hiện tại |
| `QUANTUM_SIMULATION` | Mô phỏng mạch lượng tử trên máy cổ điển | Dùng lại gói `sqz` của 6789 (nhánh `pplx/6789-v0.2.1-review-r1`), không viết trùng |
| `HYBRID_SIMULATION` | Vòng lặp cổ điển + mô phỏng lượng tử (VQE, QAOA) | Dùng lại `sqz/optimize.py` (QAOA trên Cirq) |
| `QPU` | Phần cứng lượng tử thực | **TẮT**. `envelope()` từ chối. Cần Human Governance phê duyệt nhà cung cấp và chi phí |

Không tuyên bố "lợi thế lượng tử" khi chưa có so sánh với thuật toán cổ điển tốt nhất trên cùng bài toán.

## Kiến trúc Team trong Team (đề xuất ánh xạ, không cấp ID mới)

| Nhánh Siêu Bộ Tam | Vai trò trong Backend | Team SBT hỗ trợ chuyên sâu (đề xuất) |
| --- | --- | --- |
| 6789 ⚛️ SLT • Siêu Lượng Tử | Lõi mô hình, mô phỏng, phân loại compute_class | Team toán học (A1), Team mô phỏng lượng tử (`sqz`) |
| 6788 🤖 STT • Siêu Trí Tuệ | Kiểm chứng mô hình, chống phóng đại, đánh giá ngoài mẫu | Team kiểm định (A4, A6, A8) |
| 6776 ⚙️ SPM • Siêu Phần Mềm | API, hợp đồng Gateway, triển khai Windows, giám sát, sao lưu | Team vận hành (A3, A7, A9) |

## Ứng dụng theo Chương (đã có • tiếp theo)

| Chương (đề xuất) | Đã có | Tiếp theo (ứng viên) |
| --- | --- | --- |
| 0 Không Gian | Quỹ đạo hai vật + tiếp cận gần | Nhiễu J2, xác suất va chạm (Foster/Alfano), lập lịch liên lạc trạm mặt đất |
| 1 Sự Sống • Y tế • Bảo vệ Sự Sống | SEIR, CUSUM Poisson | SEIR có cấu trúc tuổi, ước lượng Rt (Cori), phân bổ vaccine tối ưu, mô hình khí hậu–sức khoẻ |
| 2 Con Người • Giáo dục • Đào tạo | IRT 2PL | Kiểm tra thích ứng (CAT), Knowledge Tracing Bayes, lịch ôn tập giãn cách |
| 3 Ba Quỹ | 10 mô hình tài chính | Mô phỏng quỹ quay vòng có tài sản bảo đảm (cần đặc tả Ba Quỹ chính thức) |
| 5 Cộng Đồng Chi Hội | Hàng đợi M/M/c | Vị trí điểm phục vụ (p-median), lập lịch tình nguyện viên, chuỗi cung ứng cứu trợ |
| 7, 8, 9 | — | Chờ đặc tả |

## Cần đặc tả từ Human Governance trước khi xây

- **366 Team Ngày**, **249 × 10 × 10**, **200 dự án gốc**: chưa có định nghĩa máy đọc được trong hai kho đã kiểm. Cần tệp đặc tả (danh sách ID hiện hữu, quan hệ cha–con, đầu vào/đầu ra mong muốn) để gắn module vào đúng chỗ mà không cấp ID mới.
- **9397** (Link Mẫu, Website): cần xác nhận ID trang đích hiện hữu để Link Mẫu trỏ về `sandbox/6789-quant-lab`.
- **Gateway 3.0**: cần đường dẫn tài liệu hoặc nhánh; hiện chỉ đối chiếu được bản 0.5.7.
