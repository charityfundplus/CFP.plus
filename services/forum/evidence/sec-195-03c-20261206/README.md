# Evidence • SEC-195-03c • Migration 003 (RLS Văn Phòng SI AI) • 06/12/2026

**003 vẫn CHƯA áp lên Supabase** — cần Human Governance duyệt riêng. Mọi kiểm thử chạy trên cụm Postgres 16 cô lập.

## Vòng 1 — 6 phát hiện của phản biện 19–20/11 (issue #195) • commit `104c114`

| ID | Mức | Trước (003 @ a801627) | Sau |
|---|---|---|---|
| C1 | Cao | tự gắn tài liệu người khác vào nhiệm vụ mình → đọc được | bị chặn |
| C1b | TB–Cao | người ngoài cài tài liệu vào nhiệm vụ không thấy | bị chặn |
| C2 | Cao | tạo thẳng ACCEPTED + Closure không Review | bị chặn (INSERT + trigger Closure) |
| G3 | TB | giao cho người không phải lead | bị chặn |
| G4 | TB | chèn lịch sử giả | bị chặn |
| G5 | Thấp | tự khai review_round | bị chặn |

Probe hồi quy: 003 cũ `fail=14`; 003 mới `pass=21 fail=0`.

## Vòng 2 — phản biện độc lập (Claude, ngữ cảnh riêng, chỉ đọc) @ `104c114` • sửa ở `657ff08`

Kết luận người phản biện: 6 phát hiện cũ đã đóng, 0 CRITICAL/HIGH, luồng app hợp lệ đủ, down khôi phục đúng 002.
Phát hiện mới (đều CONFIRMED) và cách sửa:

| ID | Mức | Vấn đề | Sửa |
|---|---|---|---|
| NEW-2 | MEDIUM | ghi trùng sự kiện (nhiều hàng một câu lệnh), lùi/tiến ngày, đầu độc làm kẹt nhiệm vụ | `at := now()` bằng trigger (task_events, evidence, reviews, audit_log) + `UNIQUE(task_id, transition_seq)` |
| NEW-1 | MEDIUM | relation `discussion` gắn tài liệu bất kỳ → lộ chéo Văn Phòng | `discussion` chỉ tới `forum:<key>:<id>`; `lesson` chỉ tới topic của chính mình |
| NEW-3 | LOW | giả `created_at`/`updated_at` khi tạo nhiệm vụ | WITH CHECK `= now()` |
| NEW-4 | LOW | dò trạng thái nhiệm vụ không xem được qua hàm SECURITY DEFINER | hàm trả false nếu không `can_see_task` |
| NEW-5 | LOW/INFO | ref `task:0821`, ép kiểu lỗi | regex không số 0 đầu; ép kiểu an toàn |
| INFO-1 | INFO | hai bước chuyển trong một giao dịch bị chặn ghi sự kiện | đã gỡ (UNIQUE thay NOT EXISTS) |

## Tệp

- `findings_probe_after_fix.txt` — `tests/forum/rls_003_findings_probe.sql` (CI): `RLS003_FINDINGS pass=29 fail=0`.
- `review_attack.sql` — script tấn công do người phản biện tự viết (74 bước, trong BEGIN…ROLLBACK).
- `review_attack_after_fix.txt` — chạy lại trên bản sửa: mọi biến thể tấn công BLOCKED / 0 hàng; luồng hợp lệ OK.

## Bộ test đầy đủ sau sửa

SEC195_03B 56/56 • nâng cấp 002→003 khi có IN_REVIEW 23/23 • pytest SQLite 153 + Postgres 190 • E2E Diễn Đàn 17/17 •
Văn Phòng iPhone 31/31 • WORKER_RUNTIME=PASS • smoke HTTP 30/30.

## Còn mở (ngoài phạm vi 003)

- Giới hạn 5 việc IN_PROGRESS chỉ kiểm ở app.
- Mô hình tin cậy: không chống kẻ đã chiếm credential `office_app` (tự đặt `cfp.user_id`).
- Cần thêm một vòng kiểm chứng của SecuritySI / 87783 trước khi Human Governance duyệt áp lên Supabase sandbox.
