"""Danh mục ID HIỆN HỮU đọc từ bản clone kho CFP.plus (không mạng, không ghi).

Nguồn: (1) thư mục số ở gốc kho có index.html = trang đã tồn tại; (2) khoá của registry/ai-entity-registry.json;
(3) tên tệp registry/<ID>.md. Có mặt trong danh mục ≠ đã được Human Governance phê duyệt — chỉ chứng minh ID
không phải do gói này tạo ra. ID nằm trong vùng xung đột 69110–69119 được đánh dấu riêng.
"""

from __future__ import annotations

import json
import pathlib
import re

_DIGITS = re.compile(r"^[0-9]+$")
CONFLICT_RANGE = {str(i) for i in range(69110, 69120)}


def load(repo_root: str | pathlib.Path) -> dict[str, dict]:
    root = pathlib.Path(repo_root)
    out: dict[str, dict] = {}

    def add(i: str, src: str):
        out.setdefault(i, {"sources": [], "has_page": False, "conflict_range": i in CONFLICT_RANGE})
        out[i]["sources"].append(src)

    for d in root.iterdir():
        if d.is_dir() and _DIGITS.match(d.name) and (d / "index.html").is_file():
            add(d.name, "page")
            out[d.name]["has_page"] = True
    reg = root / "registry" / "ai-entity-registry.json"
    if reg.is_file():
        for k in json.loads(reg.read_text(encoding="utf-8")):
            if _DIGITS.match(k):
                add(k, "ai-entity-registry.json")
    for f in (root / "registry").glob("*.md") if (root / "registry").is_dir() else []:
        if _DIGITS.match(f.stem):
            add(f.stem, f"registry/{f.name}")
    return out
