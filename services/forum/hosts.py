"""ID đủ điều kiện làm chủ nhà Văn Phòng — dùng chung danh mục ID của Backend (cfpq.sbt.catalog), không dựng danh mục thứ hai.

Luật giống hệt scripts/xuat_registry.py của Backend (P9b, 317cd06): có trong danh mục Backend, ngoài dải xung đột
69110–69119, và có trang <ID>/index.html — riêng 368 theo quyết định HG 17/12/2026 (HG_HOST_NO_PAGE).
Đủ điều kiện ≠ đã mở Văn Phòng ≠ SBT đã kích hoạt (HG 20/12/2026 mục 5). Chỉ đọc, không cấp ID.
"""

from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND = REPO_ROOT / "sandbox" / "6789-quant-lab"
HG_HOST_NO_PAGE = {"368"}


@lru_cache(maxsize=1)
def backend_catalog() -> dict[str, dict]:
    if str(BACKEND) not in sys.path:
        sys.path.append(str(BACKEND))
    from cfpq.sbt import catalog  # danh mục của Backend, chỉ đọc
    return catalog.build(REPO_ROOT)


def host_ok(cid: str, cat: dict | None = None) -> bool:
    cat = backend_catalog() if cat is None else cat
    c = cat.get(cid)
    return bool(c) and not c["conflict_range"] and (c["has_page"] or cid in HG_HOST_NO_PAGE)


def eligible(cat: dict | None = None) -> list[str]:
    cat = backend_catalog() if cat is None else cat
    return sorted((i for i in cat if host_ok(i, cat)), key=lambda x: (len(x), x))
