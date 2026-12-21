# Phương án VPS Boston 2 (6776, 21/12/2026) • CHỈ ĐỌC cho tới khi Human Governance duyệt

VPS dùng chung mã với Lenovo (cùng thư mục sandbox/temporal-sbt-v2, cùng Gateway 3.0 Sandbox qua https), không có
Backend hay Gateway thứ hai, không cài trùng dịch vụ. Hồ sơ máy: `may/vps.env.mau` (kiểm bằng `python3 kiem_may.py`).

## Bây giờ (chỉ đọc, qua Hostinger Agent hoặc phiên SSH anh mở)

1. Đối chiếu đầu ra 3 mẫu kiểm kê của anh: VPS đã có Temporal hay chưa, cổng, container. Chưa có đầu ra thì dừng ở đây.
2. Nếu VPS đã có bản sao kho: `python3 dong_bo_backend.py <commit Render> <đường dẫn 6789-quant-lab trên VPS>` để biết
   Backend trên VPS có cùng bản với Render không (chỉ đọc).
3. `SITE=vps_boston2 TEMPORAL_SERVER_LOCAL=<địa chỉ Temporal trên VPS nếu có> python3 giam_sat.py --mot-lan`: một lượt
   giám sát chỉ đọc (API Render, phiên bản, Temporal, CPU/RAM/ổ đĩa); chỉ ghi vào thư mục state/giam-sat của chính nó.

## Sau khi Human Governance duyệt riêng cho VPS

- Token tác nhân riêng cho VPS (tối thiểu, có hạn, thu hồi được; cùng mẫu đề xuất token Lenovo), không dùng chung token.
- `chay_luong_that.py` dùng chung với Lenovo: hai máy gửi nhịp tim tới cùng bộ giao việc. Lenovo ngủ, tắt hay mất mạng
  thì bộ giao việc thấy mất nhịp tim và giao việc đủ điều kiện cho VPS (Team dự phòng), không giao trùng.
- Tự khởi động trên VPS dùng dịch vụ hiện có của VPS (theo kiểm kê), không thêm dịch vụ trùng.
