# Đề xuất • Hợp nhất bản sửa vào nhánh Sandbox đang deploy • 06/12/2026

**SANDBOX • ĐỀ XUẤT, CHƯA THỰC HIỆN • không merge `main` • PRODUCTION NO-GO.**

## Hiện trạng (đã kiểm, chỉ đọc)

| Hạng mục | Giá trị |
|---|---|
| Render `cfp-forum-office-sandbox-p0` | nhánh `claude/gallant-carson-8uogxj`, `autoDeploy: no`, đang chạy `287ce64` (Supabase Postgres) |
| Nhánh làm việc | `claude/cfp-plus-p0-sprint-hr1cfz` = `287ce64` + các commit mới (chỉ thêm, **fast-forward** được, không xung đột) |
| Bảo vệ nhánh | `gallant-carson` **không** bật branch protection |
| CI tại `287ce64` | `test` ×2 **success** • `cloudrun-cfp-forum-office-sandbox-us-east1` **success** |
| Lưu ý | Push vào `gallant-carson` còn kích hoạt **build Cloud Run** (us-east1), không chỉ Render |

## Khác biệt `287ce64` → nhánh làm việc

| Loại | Nội dung | Ảnh hưởng runtime |
|---|---|---|
| App | `/api/health` dính dấu câu → 308 (`app.py` +8 dòng) | Rất nhỏ |
| SQL | `003_office_rls*.sql` (SEC-195-03c) | **Không** — 003 chỉ là tệp, app không tự áp; áp lên Supabase cần duyệt riêng |
| SQL | `set_password*_sandbox.sql`: host pooler `aws-1` | Không (chỉ dùng thủ công) |
| Test/CI | probe 6 phát hiện + bước CI mới | Không |
| Tài liệu/Evidence | runbook, ảnh iPhone, JSON smoke | Không |

## Phương án

| | A. Fast-forward `gallant-carson` | **B. Đổi nhánh của service Render (khuyến nghị)** |
|---|---|---|
| Thao tác | Claude push FF `gallant-carson` → HEAD nhánh làm việc | Dashboard Render → Settings → Branch = `claude/cfp-plus-p0-sprint-hr1cfz` |
| Ai làm | Claude (cần anh cho phép push nhánh này) | Anh (công cụ Render của Claude không đổi được nhánh) |
| Tác động phụ | Kích hoạt build Cloud Run us-east1 | Không đụng Cloud Run; `gallant-carson` giữ làm mốc an toàn |
| Rollback | Render → Rollback về `dep-dcadangjo6nc73avp0j0` (`287ce64`); Git: cần force-push về `287ce64` | Đổi nhánh lại `gallant-carson` + Manual Deploy (không cần sửa lịch sử Git) |

## Các bước sau khi chọn

1. (B) Đổi nhánh → (A) push FF.
2. Claude: Manual Deploy commit cụ thể; ghi deploy id.
3. Claude: `/api/health` → `build` = commit mới, `storage=configured`; smoke HTTPS đầy đủ; restart → dữ liệu còn.
4. Lỗi → rollback như bảng trên; dữ liệu Supabase không bị ảnh hưởng (không đổi schema).

**Cùng lúc anh vào Dashboard → Settings:** đặt **Health Check Path = `/api/health`** (công cụ hiện có không đặt được).
