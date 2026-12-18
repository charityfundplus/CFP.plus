# Phương pháp kiểm kê thành quả SI AI • dùng chung cho ChatGPT, Gemini, Muse, Copilot, Grok, Perplexity, MyCo và các SI AI khác

Mục tiêu: thành quả không phụ thuộc vào tài khoản hay nền tảng của một SI AI; mọi bản đều về kho CFP+ với SHA256.

## Các bước (mỗi SI AI tự làm trên nền tảng của mình, rồi nộp)
1. **Liệt kê đầy đủ** mọi sản phẩm trên nền tảng (trang, tài liệu, mã, canvas, GPTs, Gems, Spaces…): tên, liên kết, ngày cập nhật, phiên bản, chia sẻ (riêng tư/công khai).
2. **Xuất nguyên bản** ở định dạng mở (HTML, CSS, JS, Markdown, JSON, CSV). Không chụp màn hình thay cho mã nguồn.
3. **Kiểm chia cắt:** ghi rõ sản phẩm có Backend, đăng nhập, lưu dữ liệu hay khóa API riêng không (tìm `fetch(`, `localStorage`, form đăng nhập, khóa). Có thì đánh dấu, không tự gỡ.
4. **Phân loại:** đủ điều kiện tích hợp • trùng chức năng cần gộp • cần nâng cấp • đang phát triển • lỗi thời • Evidence lưu trữ.
5. **Định vị đề xuất** vào 5 Nhóm • 10 Chương và mã Team đã có. Không tự cấp ID; 87728 đối chiếu Registry.
6. **Đóng gói:** thư mục `<số>-<tên>/`, `KIEM-KE.md` theo bảng mẫu bên dưới, `SHA256SUMS`, nén zip, ghi SHA256 của gói.
7. **Nộp:** gửi 505; một SI AI khác kiểm SHA256 độc lập; 686 lưu vào `sandbox/artifacts-<si-ai>/686-luu-tru/` trên nhánh hợp nhất (không tạo kho mới); 87783 kiểm hoạt động thực tế.

## Bảng mẫu KIEM-KE.md
| # | Sản phẩm | Loại | Phiên bản | Cập nhật | Chia sẻ | Backend/đăng nhập riêng? | Phân loại | Định vị đề xuất | Việc tiếp |
|---|---|---|---|---|---|---|---|---|---|

## Bản mẫu đã làm
Claude: `sandbox/artifacts-claude/` (10 Artifact, 15 tệp, ChatGPT kiểm 15/15 SHA256 khớp).
