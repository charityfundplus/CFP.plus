"""Kiểm tra bất biến: 1 ID Số = 1 Siêu Bộ Tam = 1 Team chủ nhà = 1 Link Mẫu = 1 Website.

Trả về danh sách lỗi (rỗng = đạt). Không sửa, không cấp ID. O(n) — chạy được cho 24.900 bản ghi.
"""

from __future__ import annotations

from collections import Counter
from typing import Iterable

from .model import LINK_BASE, SieuBoTam


def check_registry(sbts: Iterable[SieuBoTam], existing_ids: set[str] | None = None) -> list[str]:
    sbts = list(sbts)
    errs: list[str] = []
    for key, label in (("id", "ID"), ("host_team", "Team chủ nhà"), ("link_mau", "Link Mẫu"), ("website", "Website")):
        c = Counter(getattr(s, key) for s in sbts)
        dup = [k for k, v in c.items() if v > 1]
        if dup:
            errs.append(f"TRÙNG {label}: {dup[:5]}{'…' if len(dup) > 5 else ''} ({len(dup)})")
    for s in sbts:
        if s.link_mau != LINK_BASE + s.id:
            errs.append(f"{s.id}: Link Mẫu phải là {LINK_BASE}{s.id}, đang là {s.link_mau}")
        if s.website != LINK_BASE + s.id and not s.website.startswith(LINK_BASE + s.id + "/"):
            errs.append(f"{s.id}: Website không gắn với ID")
        if existing_ids is not None:
            if s.id not in existing_ids:
                errs.append(f"{s.id}: ID chưa có trong danh mục hiện hữu (không được cấp mới)")
            if s.host_team not in existing_ids:
                errs.append(f"{s.id}: Team chủ nhà {s.host_team} chưa có trong danh mục hiện hữu")
    # một tác nhân dẫn dắt không được dẫn hai nhánh trong cùng Siêu Bộ Tam (chống chồng chéo vai trò)
    for s in sbts:
        leads = list(s.branches.values())
        if len(set(leads)) != len(leads):
            errs.append(f"{s.id}: một tác nhân dẫn dắt nhiều nhánh")
    return errs
