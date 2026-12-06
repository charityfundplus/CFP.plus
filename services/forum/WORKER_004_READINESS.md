# Worker P0 • Migration 004 • Bảng sẵn sàng kích hoạt • 06/12/2026

**SANDBOX • CHƯA ÁP 004 lên Supabase • cần SecuritySI/ReviewSI phản biện + Human Governance duyệt.**

| Yêu cầu | Cơ chế đã có | Bằng chứng (cụm Postgres 16 cô lập) |
|---|---|---|
| Danh tính riêng, quyền tối thiểu | schema `cfp_worker`, role `worker_app`; không USAGE trên `cfp_office`/`cfp_forum_*` và ngược lại | `worker_cross_usage=0`, RLS bật+FORCE 4/4 bảng |
| Scheduler | `SCHEDULE` theo khung giờ, khoá `<kind>:<khung>` | `test_worker.py` |
| Chống chạy trùng | `UNIQUE(idempotency_key)` + advisory lock + `FOR UPDATE SKIP LOCKED`, `CFP_WORKER_MAX_RUNNING` (mặc định 1) | `test_worker.py` |
| Phục hồi | lease hết hạn → trả về hàng đợi; fencing theo `attempts` (worker mất lease không ghi đè) | `test_stale_worker_cannot_overwrite_after_lease_lost` |
| Retry / dead-letter | backoff luỹ thừa, `max_attempts` → `dead` + log `alert` | `test_worker.py` |
| Heartbeat | mỗi tick; `/api/worker/status` báo trễ sau 180 s | `WORKER_RUNTIME=PASS` |
| Emergency Stop | `control.paused` — chỉ `worker_governance` đổi được; hoặc `CFP_WORKER_ENABLED=0`; dừng giữ ≥ 2 nhịp, không nhận việc | `WORKER_RUNTIME=PASS` (kill switch) |
| Nhật ký | chỉ ghi thêm (worker_app không UPDATE/DELETE) | quyền bảng |
| **Giới hạn tài nguyên (mới 06/12)** | `worker_app`: connection limit 5, `statement_timeout 15s`, `idle_in_transaction_session_timeout 60s`, `lock_timeout 10s` | `pg_roles.rolconfig` + `test_migration_004_matches_code` |
| Việc P0 | chỉ `registry_integrity` (ĐỌC registry, phát hiện đổi Canonical/Parent) — không thay mặt SI AI nào | — |

## Giới hạn trung thực

- **Không chạy được 24/24 trên gói Free**: Render Free ngủ sau ~15 phút không truy cập; worker chạy trong tiến trình
  web (`CFP_WORKER_INPROCESS`) cũng ngủ theo. 24/24 thật cần một tiến trình luôn thức (Background Worker trả phí,
  hoặc lịch chạy bên ngoài đánh thức định kỳ) — **quyết định chi phí 🔒**, chưa làm.
- Chưa có kênh cảnh báo email/push (không phát sinh chi phí); cảnh báo = log `alert` + `/api/worker/status`.

## Các bước kích hoạt (mỗi bước 🔒 cần duyệt)

1. Phản biện độc lập 004 (quyền, RLS, giới hạn tài nguyên).
2. Áp `004_worker.sql` lên Supabase sandbox bằng role `postgres`; bật LOGIN + mật khẩu cho `worker_app`.
3. Render: `CFP_WORKER_DB` (secret) + `CFP_WORKER_INPROCESS=1`; deploy; smoke HTTPS phần worker phải PASS (hiện 2 FAIL đúng dự kiến).
4. Diễn tập Emergency Stop trên sandbox: pause → ≥ 2 nhịp không nhận việc → resume.
