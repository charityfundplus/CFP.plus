"""Xuất Website và Link Mẫu tĩnh cho toàn bộ ID có sẵn (Sandbox, chỉ đọc, không phụ thuộc Google Cloud).

Dùng Backend SBT và trang `/sbt/{ID}/page` sẵn có (không xây trùng). Chỉ lấy ID đã có trang trong kho CFP.plus
(không cấp ID mới), thêm 368 • Dot (Team chủ nhà mẫu theo PR #261). Kết quả là thư mục HTML tĩnh để người đủ quyền
review rồi đặt lên hạ tầng miễn phí sẵn có (ví dụ Cloudflare Pages Sandbox). Không triển khai, không đổi DNS.

    PYTHONPATH=. python scripts/export_link_mau_sandbox.py <thư mục mới>
"""

from __future__ import annotations

import hashlib
import html
import json
import pathlib
import secrets
import shutil
import sys

from fastapi.testclient import TestClient

from cfpq.api import create_app
from cfpq.sbt import catalog

HOST = "368"
BR = ("6789", "6788", "6776")
UNASSIGNED = "Chưa chỉ định"                             # vị trí trống, không dùng nhãn vai giả
NOTE = "SANDBOX PRACTICE GO • PRODUCTION NO GO"


def _ok(r, code=200):
    if r.status_code != code:
        raise SystemExit(f"{r.request.method} {r.request.url.path} -> {r.status_code}: {r.text[:200]}")
    return r.json() if "json" in r.headers.get("content-type", "") else r.text


def main(out: pathlib.Path) -> dict:
    out = pathlib.Path(out)
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} đã có dữ liệu, không ghi đè")
    out.mkdir(parents=True, exist_ok=True)
    repo = pathlib.Path(__file__).resolve().parents[3]
    cat = catalog.build(repo)
    ids = sorted({i for i, v in cat.items() if v["has_page"] and not v["conflict_range"]} | {HOST})
    op = secrets.token_urlsafe(24)                         # chỉ trong bộ nhớ, không ghi ra đĩa
    c = TestClient(create_app(op, ":memory:", f"sqlite:///{out / 'sbt.sqlite'}", str(repo)))
    h = {"Authorization": f"Bearer {op}", "X-CFP-Branch": "6789"}
    site = out / "site"
    for i in ids:
        _ok(c.post("/sbt", json={"id": i, "leads": {b: f"{UNASSIGNED} • trưởng nhánh {b}" for b in BR}}, headers=h), 201)
        (site / i).mkdir(parents=True)
        (site / i / "index.html").write_text(_ok(c.get(f"/sbt/{i}/page", headers=h)), encoding="utf-8")
    (site / HOST / "board.html").write_text(_ok(c.get(f"/sbt/{HOST}/board", headers=h)), encoding="utf-8")
    (out / f"report_{HOST}.json").write_text(json.dumps(_ok(c.get(f"/sbt/{HOST}/report", headers=h)),
                                                        ensure_ascii=False, indent=1), encoding="utf-8")
    shutil.copyfile(repo / "styles.css", site / "styles.css")
    rows = "".join(f'<li><a href="{html.escape(i)}/">{html.escape(i)}</a></li>' for i in ids)
    (site / "index.html").write_text(f"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><title>Link Mẫu CFP+ • Sandbox</title><link rel="stylesheet" href="styles.css"></head>
<body><main><p>{NOTE}</p><h1>Website và Link Mẫu • {len(ids)} ID có sẵn</h1>
<p>Bản tĩnh, chỉ đọc, dựng từ Backend SBT. Không cấp ID mới. Quyết định chính thức chuyển Human Governance.</p>
<ul>{rows}</ul></main></body></html>
""", encoding="utf-8")
    inv = _ok(c.get("/sbt/invariants", headers=h))
    manifest = {"note": NOTE + " • không chứa token", "count": len(ids), "ids": ids,
                "host": HOST, "host_has_page_in_repo": cat[HOST]["has_page"],
                "source": "Backend SBT /sbt/{ID}/page; catalog ID có trang trong kho CFP.plus",
                "invariants_ok": inv["ok"], "google_cloud": "không phụ thuộc",
                "leads": f"{UNASSIGNED} (chờ Human Governance chỉ định tác nhân thật)", "acceptance": "chưa nghiệm thu"}
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    sums = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(out).as_posix()}"
            for p in sorted(out.rglob("*")) if p.is_file()]
    (out / "SHA256SUMS").write_text("\n".join(sums) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    print(json.dumps({k: v for k, v in main(pathlib.Path(sys.argv[1])).items() if k != "ids"}, ensure_ascii=False))
