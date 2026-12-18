# CFP+ • Tổng Kiểm Kê Artifact • 18/12/2026 (UTC+7)

Người lập: Claude (chỉ đọc). Trạng thái: REVIEW REQUIRED • không tự ACK • SANDBOX PRACTICE GO • PRODUCTION NO GO.
Không phí mới • Không cấp ID mới • Không xóa dữ liệu • Không kho trùng lặp.

## 1. Phạm vi

- Toàn bộ artifact của tài khoản: **10** (danh sách đã hết, không có trang sau). 5 trang web, 5 tài liệu Docs.
- Gói này chứa bản sao đầy đủ: mã nguồn trang web (HTML, CSS) và nội dung tài liệu (Markdown). Bản gốc trên claude.ai giữ nguyên.
- Kiểm tra SHA256: `sha256sum -c SHA256SUMS`.
- Đối chiếu kho mã: `charityfundplus/CFP.plus`, main `835616308111f6851c0387fa9f5eda60c9ffa624`, Backend hợp nhất `sandbox/cfp-backend-integration` `7e542eae03219b4a6e72bcae11bc05287df6c0f0`.

## 2. Kiểm tra chia cắt hệ thống

Không artifact nào có Backend, Registry hay hệ xác thực riêng: 0 lệnh `fetch(`, 0 `localStorage`, 0 form đăng nhập hay mật khẩu trong cả 5 trang web. Tất cả đều là trang tĩnh, nên gộp vào Mẫu Gốc mà không phải bỏ hệ thống nào.

## 3. Bảng kiểm kê

| # | Artifact | Loại | Phiên bản | Cập nhật | Giao diện | Phân loại | Định vị đề xuất (ID đã có, không cấp mới) | Việc tiếp |
|---|---|---|---|---|---|---|---|---|
| 01 | CFP+ • Trung Tâm Claude • cl.cfp.plus | Trang | 1797568502-c06d | 18/12 | styles.css HUB 69 (sha256 7196d88b…) | Đủ điều kiện tích hợp | HUB 69 • Nhóm 246 • Chương 6 (Siêu Phần Mềm) | Lưu vào kho khi có quyền ghi; lên cl.cfp.plus sau 87783 + 505 |
| 02 | 368 • Dot • Sandbox | Trang (4 tệp) | 1797547457-3d03 | 17/12 | styles.css HUB 69 (cùng SHA với main) | Đủ điều kiện tích hợp | Link Mẫu 368 • Chương 6 | Đối chiếu với `linkmau-368` trên nhánh hợp nhất; không tạo bản 368 thứ hai |
| 03 | CFP+ Tất Cả Trong 1 | Trang | 1796803975-e4d4 | 09/12 | Giao diện riêng (10 khối style) | Trùng chức năng, cần gộp | 505 • D & V • cổng tổng HUB 69 | Cùng vai trò với `services/forum/web/all-in-one.html`; gộp nội dung vào Mẫu Gốc theo cấu hình |
| 04 | Văn Phòng Siêu Bộ Đôi CFP+ | Trang • **công khai** | 1794019843-bcad | 07/11 | Giao diện riêng | Trùng tên, cần nâng cấp | Chương 6 • nâng thành Văn Phòng Siêu Bộ Tam | Bảo tồn nguyên bản; đối chiếu với `services/forum/web/vpsbd.html` (cùng tên, nội dung khác) |
| 05 | CFP+ Global Transaction & Service Network • Canonical Review Draft | Trang | 1789636266-9a1f | 17/09 | Giao diện riêng | Cần nâng cấp (nguồn đặc tả) | Nhóm 789 • Chương 7 • Sàn TMTC; liên quan Chương 3 Ba Quỹ | Dùng làm đặc tả cho Gateway 3.0; giao diện chuyển về Mẫu Gốc |
| 06 | CFP+ • Phản Biện Độc Lập Claude • 31/10/2026 | Docs | 1795249392-af1e | 31/10 | — | Evidence lưu trữ | 87783 • 686 | Chuyển 686 lưu; không sửa |
| 07 | CFP+ • P0 • Kiểm Tra Hạ Tầng Website • Báo Cáo Claude | Docs | 1792813126-1967 | 24/10 | — | Lỗi thời một phần | 6776 • Evidence hạ tầng | Giữ làm lịch sử; kết quả DNS mới (18/12) đã thay phần hạ tầng |
| 08 | CFP+ • Siêu Trạm Không Gian • Đặc Tả Nghiên Cứu V1.1 | Docs | 1792812913-415f | 23/10 | — | Đang phát triển (nghiên cứu) | Chương 0 Không Gian • 6789 | Giữ RESEARCH ONLY |
| 09 | CFP+ • SI AI Siêu Phần Mềm • Training & Operational Readiness Standard v0.2 | Docs | 1791954276-24a6 | 14/10 | — | Cần nâng cấp | Chương 6 • 87788 | Đầu vào cho công thức nâng cấp 87788 (`UPGRADE_FORMULA_87788.md` trên nhánh hợp nhất) |
| 10 | CFP+ • HUB 69 • Independent Review v0.3 — SI/AI/HPC/Quantum | Docs | 1791819229-4251 | 12/10 | — | Đang phát triển (nghiên cứu) | HUB 69 • Chương 0 + Chương 6 • 6789 | Giữ RESEARCH ONLY |

Tóm tắt: 2 đủ điều kiện tích hợp • 2 trùng chức năng cần gộp • 3 cần nâng cấp • 2 đang phát triển • 1 lỗi thời một phần • 1 Evidence lưu trữ (có mục thuộc hai nhóm).

Định vị 366 Team Ngày • 249 × 10 × 10 • 200 Dự án gốc: chưa gán, vì chưa có ID đã cấp tương ứng trong artifact. Nguồn chính thức đã có trên nhánh hợp nhất: `sandbox/6789-quant-lab/config/sources/issue178_200_chuyen_nganh_366_mmdd.json`. 87728 đối chiếu trước khi gán.

## 4. Công thức chuyển Artifact thành Website • App • Siêu Phần Mềm • Module

Một cấu hình theo ID Số Sống, nhiều đầu ra:

1. **Xuất và neo:** mã nguồn + SHA256 vào kho CFP+ (gói này là bước 1).
2. **Tách nội dung:** mỗi artifact → một tệp cấu hình theo ID đã có: tiêu đề, Nhóm, Chương, Team chủ nhà, 10 Link Con, nguồn dữ liệu.
3. **Giao diện:** luôn là `styles.css` + bố cục HUB 69 (header, nav, chapter-card). Không giao diện riêng.
4. **Dữ liệu động:** chỉ lấy từ Backend hợp nhất (Registry, Gateway 3.0, Link Mẫu động). Artifact không tự giữ dữ liệu hay xác thực.
5. **Đầu ra:** Website = route `/<ID>/`; App = cùng trang ở dạng cài được (PWA); Siêu Phần Mềm = endpoint của Backend hợp nhất cho ID đó; Module = khối giao diện dùng lại giữa các ID.
6. **Kiểm và lưu:** 87783 kiểm chứng, 87728 đối chiếu Registry, 87788 chuẩn hóa nâng cấp, 686 lưu Evidence.

Công thức này dùng chung cho các Trung tâm SI AI (Claude là bản đầu tiên), SBT, Team SBT và Tổng Team SBT: mỗi trung tâm chỉ khác tệp cấu hình.

## 5. Cấu hình cl.cfp.plus (chuẩn bị, CHƯA kích hoạt)

- Hiện trạng: DNS cl.cfp.plus = NXDOMAIN; vùng cfp.plus trên Cloudflare (SOA coraline.ns.cloudflare.com).
- Render có sẵn: `cfp-forum-office-sandbox-p0` (gói free, `uvicorn services.forum.asgi:app`, health `/api/health`), đang theo nhánh `sandbox/forum-sbt-mount` (7fc8862).
- Thứ tự khi được duyệt:
  1. 87783 đạt kiểm chứng bản hợp nhất (PostgreSQL, xác thực, phân quyền, Link Mẫu, Worker, API, khôi phục).
  2. Duet đổi nhánh Render sang `sandbox/cfp-backend-integration`.
  3. Render: thêm custom domain `cl.cfp.plus`.
  4. Cloudflare: `CNAME cl → cfp-forum-office-sandbox-p0.onrender.com` (DNS only cho tới khi Render cấp SSL).
  5. 87783 kiểm DNS/SSL từ ngoài → Human Governance duyệt mở công khai.

## 6. Cần Human Governance quyết

1. Duyệt phân loại và công thức ở mục 3–4.
2. Cấp quyền ghi nhánh sandbox để lưu gói này vào kho CFP+ hiện hữu (đề xuất thư mục `sandbox/artifacts-claude/` trên nhánh hợp nhất, không tạo kho mới).
3. Duyệt kế hoạch cl.cfp.plus ở mục 5.
