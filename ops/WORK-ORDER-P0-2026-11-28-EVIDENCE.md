# CFP+ • WORK ORDER P0 • 28/11/2026 • EVIDENCE

Trạng thái chung: SANDBOX • không phát sinh chi phí • không tạo Website mới • không kích hoạt Production.

| # | Nhiệm vụ | Kết quả | Trạng thái |
|---|---|---|---|
| 1 | Banner 5 Nhóm | Banner mới có trong Canva Uploads (`cfpplus-banner.png`, 1400×180: D • V, 000, 135, 246, 789). Banner cũ (000 Khởi Tạo • 135 • 246 • 789 • **69 HUB**, sai cấu trúc 5 Nhóm) nằm trong file Canva Code `DAHZcr4iJj4`. API Canva trả `type: unsupported` cho cả 3 trang của file này, nên không thể thay thế banner qua API. | BLOCKED: chờ thao tác trong trình biên tập Canva Code |
| 2 | Bản trình bày 19 trang `DAHcHFCo-cU` | Đã rà 19 trang. Đã sửa trang 10 từ "Ba Quý" thành **"Ba Quỹ"** (đúng thuật ngữ chuẩn, 117 lần trong repo). Trang 19 thêm dòng **Link Mẫu • cfp.plus/69 \| Website • cfp.plus** (liên kết tới https://cfp.plus/69/). 5 Nhóm, 10 Chương và Siêu Bộ Tam (Chương 6) đều nhất quán. Đã kiểm tra hình thu nhỏ trước và sau khi sửa, và đã lưu (commit). | DONE |
| 3 | Canva Code `canva.link/3yriwsx5dmmnzq1` | Shortlink dẫn tới `DAHZcr4iJj4` ("Website CFP+ App, Sàn TMTC, CTTTC và Diễn Đàn SI AI"). Đọc được metadata và hình thu nhỏ; source/nội dung các trang không truy cập được qua API (`unsupported`). Không lặp lại thao tác chuyển hướng. | BLOCKED: xem phương án bên dưới |
| 4 | Website (repo) | `index.html`: lưới "5 Nhóm" thiếu **D • V** và có thẻ "Nhóm 0" không thuộc 5 Nhóm. Đã sửa thành D • V, 000, 135, 246, 789; Nhóm 246 ghi "6 Siêu Bộ Tam". `run_ctttc_v066_tests.py`: 204/204 PASS. | DONE (branch, chưa deploy) |
| 5 | Điều phối / Evidence | Ghi tại file này và một bình luận duy nhất ở GitHub #178. | DONE |

## Phương án Canva Code (giao 6776 • Siêu Phần Mềm)

1. **Khôi phục trong Canva:** người có quyền mở `DAHZcr4iJj4` trong trình biên tập Canva Code, dùng AI đã được nạp lại hạn mức ngày 28/11/2026 để thay khối banner trang 1 bằng ảnh `MAHcLmk138k` (`cfpplus-banner.png`). Mất khoảng 5 phút, không phát sinh chi phí.
2. **Thay thế bằng nguồn trong repo (nếu bước 1 không được):** dựng lại phần nhúng dưới dạng HTML tĩnh trong repo `charityfundplus/cfp.plus` (đường dẫn sẵn có, không tạo Website trùng), xem thử ở sandbox, rồi nhúng lại vào Canva bằng URL công khai đã duyệt. Source khi đó do GitHub quản lý, không còn phụ thuộc vào Canva Code.

## Còn mở (cần Human Governance nếu vượt thẩm quyền)

- Thay banner trong Canva Code: cần thao tác thủ công ở trình biên tập.
- Deploy `index.html` lên Production: chưa đủ điều kiện, KHÔNG kích hoạt.
