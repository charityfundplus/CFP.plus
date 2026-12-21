"""Phân loại cấu hình kho dữ liệu, đóng khi lỗi (HG 21/12/2026 22:58Z, P0 "Hóa giải điểm nghẽn vận hành").

Lỗi đã tái hiện (6788, 87783 trên 3e9623c): chuỗi kết nối PostgreSQL viết thiếu tiền tố (dạng "user:mk@host:5432/db"
hoặc dạng "host=… password=…") bị Gateway 3.0 hiểu là đường dẫn tệp SQLite: dịch vụ chạy trên kho tạm và tạo tệp có
mật khẩu trong tên. Khoảng trắng đầu chuỗi hoặc scheme viết hoa làm dịch vụ lỗi thẳng thay vì báo cấu hình sai.

Quy tắc ở đây (dùng chung cho Gateway 3.0, kho Siêu Bộ Tam và bộ đánh giá kho bền vững):
* "postgresql": đúng một trong các tiền tố postgresql://, postgresql+psycopg://, postgres:// (chữ thường, không khoảng
  trắng hay ký tự điều khiển ở bất cứ đâu).
* "bo_nho": :memory:, sqlite://, sqlite:///:memory:.
* "sqlite": đường dẫn tệp (hoặc sqlite:///<đường dẫn>) KHÔNG mang dấu hiệu nào của chuỗi kết nối: không "://", "@",
  "=", "%", "?", "#", dấu nháy, ký tự điều khiển, khoảng trắng đầu/cuối, không "host:cổng", không chứa các chữ postgres,
  password, passwd, pooler, supabase (không phân biệt hoa thường).
* "khong_hop_le": mọi thứ khác. Không bao giờ mở tệp, không bao giờ in lại giá trị (có thể chứa mật khẩu).
"""
from __future__ import annotations

import re

PG_PREFIXES = ("postgresql://", "postgresql+psycopg://", "postgres://")
BO_NHO = (":memory:", "sqlite://", "sqlite:///:memory:")
_CAM_KY_TU = re.compile(r"[@=%?#'\"`\x00-\x1f\x7f]")
_CAM_CHU = re.compile(r"postgres|password|passwd|pooler|supabase|://", re.I)
_HOST_CONG = re.compile(r"[A-Za-z0-9.-]:\d{2,5}(?:[/\\]|$)")
_O_DIA = re.compile(r"^[A-Za-z]:[\\/]")
_PG_CAM = re.compile(r"[\s'\"`\x00-\x1f\x7f]")
THONG_BAO = ("không phải URL PostgreSQL (postgresql://…) hay đường dẫn tệp SQLite hợp lệ; đóng khi lỗi, không mở kho tạm "
             "(giá trị không in ra vì có thể chứa mật khẩu)")


def _duong_dan_an_toan(p: str) -> bool:
    if not p or p != p.strip() or _CAM_KY_TU.search(p) or _CAM_CHU.search(p):
        return False
    than = p[2:] if _O_DIA.match(p) else p          # bỏ ổ đĩa Windows "C:\" trước khi tìm "host:cổng"
    if ":" in than or _HOST_CONG.search(than):
        return False
    return True


def phan_loai(url) -> str:
    """postgresql | bo_nho | sqlite | khong_hop_le | chua_dat. Không giữ, không trả lại giá trị."""
    if url is None or url == "":
        return "chua_dat"
    u = str(url)
    if u.startswith(PG_PREFIXES):
        con_lai = u[len(next(x for x in PG_PREFIXES if u.startswith(x))):]
        return "khong_hop_le" if _PG_CAM.search(u) or not con_lai else "postgresql"
    if u in BO_NHO:
        return "bo_nho"
    if u.startswith("sqlite:///"):
        return "sqlite" if _duong_dan_an_toan(u[len("sqlite:///"):]) else "khong_hop_le"
    return "sqlite" if _duong_dan_an_toan(u) else "khong_hop_le"


def bat_buoc_hop_le(ten: str, url) -> str:
    """Trả loại kho; khong_hop_le thì ném ValueError với thông báo KHÔNG chứa giá trị."""
    loai = phan_loai(url)
    if loai == "khong_hop_le":
        raise ValueError(f"{ten}: {THONG_BAO}")
    return loai
