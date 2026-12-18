# Công cụ điều phối và tự giám sát CFP+ (505) • `cfpq.ops`

**SANDBOX PRACTICE GO • PRODUCTION NO GO** • Trạng thái: kiểm thử tự động trên Linux; **NOT VERIFIED trên Windows**;
chưa triển khai lên bất kỳ máy chủ nào. Chờ 87783 kiểm chứng độc lập.

Không dùng n8n hay nền tảng điều phối bên ngoài. Chỉ cần Python + thư viện đã khoá trong `requirements-lock.txt`
(FastAPI, SQLAlchemy) và SQLite. Bộ giám sát tiến trình `scripts/cfp_supervisor.py` chỉ dùng thư viện chuẩn Python.
Không phụ thuộc Render, Cloudflare hay Google Cloud: cùng một lệnh chạy được trên Windows, máy chủ riêng và đám mây.

## Thành phần

| Thành phần | Vai trò |
| --- | --- |
| `cfpq/ops/dashboard.html` + `/ops/` | Giao diện trực quan: Tổng quan, Giao việc, Theo dõi việc, Cảnh báo, Khôi phục, Tri thức, Đề xuất nâng cấp, Báo cáo SBT |
| `cfpq/ops/monitor.py` | 10 phép kiểm: Gateway 3.0 (truy cập, chuỗi audit, lease hết hạn, việc chờ lâu, việc bị chặn, worker im lặng, bản sao lưu), SBT (chuỗi audit, bất biến), dung lượng đĩa |
| `cfpq/ops/knowledge.py` | Sổ sự cố, sổ tri thức (tỉ lệ khôi phục thành công), đề xuất nâng cấp, nhật ký nối chuỗi băm |
| `scripts/cfp_supervisor.py` | Giữ dịch vụ sống: kiểm `/health`, khởi động lại có giới hạn, gọi tự kiểm định kỳ |

Lớp này không phải lõi thứ hai: chỉ đọc và bảo trì qua `Gateway3`/`SbtStore` có sẵn. Giao việc đi qua API tác nhân hiện có
(`POST /sbt/{ID}/gw3/tasks` với token tác nhân); token vận hành không giao việc được.

## Quy tắc an toàn (có kiểm thử)

- Tự sửa chỉ khi `CFPQ_SANDBOX=1`. Mặc định tắt: ngoài Sandbox chỉ ghi sự cố, nút khôi phục trả 403.
- Hành động tự động chỉ gồm việc an toàn, đảo ngược được: trả lại lease hết hạn về hàng đợi, tạo bản sao lưu mới
  (không ghi đè), kiểm lại chuỗi audit. Không xoá dữ liệu.
- Chuỗi audit hỏng là CRITICAL: không tự sửa, chỉ ghi sự cố và lập đề xuất.
- Thay đổi quan trọng chỉ là **đề xuất** (`PROPOSED`). Duyệt/bác cần token Human Governance (`CFPQ_HG_TOKEN`) và mã quyết định;
  không có token thì cổng đóng (503). Duyệt chỉ ghi nhận, `applied` luôn là `false`; máy không tự áp dụng, không tự ACK.
- Giới hạn khởi động lại mỗi giờ; vượt giới hạn thì dừng và lập đề xuất. Token chỉ gửi tới địa chỉ loopback,
  gọi thẳng không qua proxy (bỏ qua HTTP_PROXY và proxy hệ thống Windows) và không theo chuyển hướng.
- Trang `/ops/` không chứa dữ liệu hay bí mật; dữ liệu cần token vận hành (giữ trong sessionStorage của trình duyệt).

## Chạy (giống nhau trên Windows, Linux, máy chủ riêng)

Biến môi trường như phần P3 của `windows/README_WINDOWS.md`, thêm:

| Biến | Ghi chú |
| --- | --- |
| `CFPQ_GW3_DB` | Tệp SQLite của Gateway 3.0 (bắt buộc để có hàng đợi) |
| `CFPQ_OPS_DB` | Tệp SQLite của lớp tự giám sát; mặc định `ops.sqlite` cạnh `CFPQ_GW3_DB` |
| `CFPQ_SANDBOX` | `1` mới cho tự khôi phục; bỏ trống = chỉ giám sát |
| `CFPQ_OPS_BACKUP_DIR` | Thư mục sao lưu Gateway 3.0 (không dùng `/tmp` cho dữ liệu chính thức) |

```
python scripts/cfp_supervisor.py --sandbox --health-url http://127.0.0.1:8765/health \
  --checks-url http://127.0.0.1:8765/ops/api/checks/run --interval 10 --checks-every 30 \
  --ops-db <thư mục dữ liệu>/ops-supervisor.sqlite --log-file <thư mục log>/supervisor.jsonl \
  -- python -m uvicorn cfpq.ops.app:app_from_env --factory --host 127.0.0.1 --port 8765
```

Mở `http://127.0.0.1:8765/ops/`, dán token vận hành. Windows: chạy cùng lệnh trong PowerShell (thay `\` bằng `` ` ``);
để tự chạy khi đăng nhập có thể đăng ký một tác vụ Task Scheduler gọi lệnh trên (chưa kiểm trên Windows).
Linux/máy chủ riêng: một unit systemd `ExecStart=` gọi lệnh trên, `Restart=on-failure`.
Trên Render hiện có, muốn có `/ops/` phải đổi lệnh khởi động sang `cfpq.ops.app:app_from_env`: đây là bước riêng cần Human Governance duyệt.

## Kiểm chứng

`python -m pytest tests/test_ops_orchestrator.py -q` (24 kiểm thử) và toàn bộ `python -m pytest -q`.
