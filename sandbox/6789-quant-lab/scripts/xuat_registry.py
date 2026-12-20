"""Xuất bảng đối chiếu ID hiện hữu (CSV + JSON) cho nhân rộng SBT và Temporal V2. Chỉ đọc, không cấp ID mới.

Ghép hai nguồn đã có trong kho:
- Registry 1,558 (6789-registry-coverage.json, commit 28eeb03, SHA256 kiểm cứng như plan_scaling_1558.py): vai, chương,
  nhóm, trạng thái nguồn (source_match | unbound | review_overlap), dòng nguồn.
- Danh mục ID của Backend (cfpq.sbt.catalog): có trang hay không, dải xung đột, nguồn trong kho.
Mỗi ID một dòng; cột co_the_lam_chu_nha theo đúng luật của bản dựng (có trang, ngoài dải xung đột; riêng 368 theo
quyết định HG 17/12/2026). Không suy diễn, không thêm ID.

    git show 28eeb03:research/quantum-vault/evidence/6789-registry-coverage.json > /tmp/cov.json
    PYTHONPATH=. python scripts/xuat_registry.py /tmp/cov.json <thư mục mới>
"""

from __future__ import annotations

import csv
import hashlib
import json
import pathlib
import sys

from cfpq.sbt import catalog
from cfpq.sbt.scaling import REGISTRY_1558_SHA256

ROOT = pathlib.Path(__file__).resolve().parents[1]
HG_HOST_NO_PAGE = {"368"}            # cùng ngoại lệ với scripts/build_sbt_368_sandbox.py
LINK_BASE = "https://cfp.plus/"
COLS = ["id", "trong_registry_1558", "trang_thai_nguon", "vai", "chuong", "nhom", "nhom_phu", "trong_danh_muc_backend",
        "co_trang", "dai_xung_dot", "co_the_lam_chu_nha", "link_mau", "nguon"]


def build(cov: dict, cat: dict) -> list[dict]:
    rec = cov["records"]
    rows = []
    for i in sorted(set(rec) | set(cat), key=lambda x: (len(x), x)):
        r, c = rec.get(i, {}), cat.get(i, {})
        has_page, conflict = bool(c.get("has_page")), bool(c.get("conflict_range"))
        host_ok = i in cat and not conflict and (has_page or i in HG_HOST_NO_PAGE)
        rows.append({
            "id": i, "trong_registry_1558": i in rec, "trang_thai_nguon": r.get("status", ""),
            "vai": ";".join(r.get("roles", [])), "chuong": r.get("chapter", ""), "nhom": r.get("group", ""),
            "nhom_phu": ";".join(r.get("additional_groups", [])), "trong_danh_muc_backend": i in cat,
            "co_trang": has_page, "dai_xung_dot": conflict, "co_the_lam_chu_nha": host_ok,
            "link_mau": LINK_BASE + i if host_ok else "",
            "nguon": ";".join(sorted(set(r.get("sources", [])) | set(c.get("sources", [])))),
        })
    return rows


def summary(rows: list[dict]) -> dict:
    def count(key, pred=lambda r: True):
        out: dict[str, int] = {}
        for r in rows:
            if pred(r):
                out[str(r[key])] = out.get(str(r[key]), 0) + 1
        return dict(sorted(out.items()))
    host = [r for r in rows if r["co_the_lam_chu_nha"]]
    return {"tong_id": len(rows), "trong_registry_1558": sum(r["trong_registry_1558"] for r in rows),
            "trong_danh_muc_backend": sum(r["trong_danh_muc_backend"] for r in rows),
            "trang_thai_nguon": count("trang_thai_nguon"), "co_the_lam_chu_nha": len(host),
            "chu_nha_theo_chuong": count("chuong", lambda r: r["co_the_lam_chu_nha"]),
            "source_match_theo_chuong": count("chuong", lambda r: r["trang_thai_nguon"] == "source_match"),
            "ghi_chu": "Chỉ đọc. Không ID mới. 'unbound' = chưa có nguồn, chưa kích hoạt được khi chưa có quyết định HG."}


def main(cov_path: pathlib.Path, out: pathlib.Path) -> dict:
    raw = pathlib.Path(cov_path).read_bytes()
    h = hashlib.sha256(raw).hexdigest()
    if h != REGISTRY_1558_SHA256:
        raise SystemExit(f"SHA256 của Registry 1,558 không khớp: {h}")
    out = pathlib.Path(out)
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} đã có dữ liệu, không ghi đè")
    out.mkdir(parents=True, exist_ok=True)
    rows = build(json.loads(raw), catalog.build(ROOT.parents[1]))
    with open(out / "registry_doi_chieu.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        w.writerows(rows)
    s = {**summary(rows), "nguon_registry_sha256": h, "registry_commit": json.loads(raw).get("registry_commit")}
    (out / "registry_doi_chieu.json").write_text(json.dumps({"tom_tat": s, "ids": rows}, ensure_ascii=False, indent=1),
                                                encoding="utf-8")
    return s


if __name__ == "__main__":
    print(json.dumps(main(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])), ensure_ascii=False, indent=1))
