"""Ảnh chụp tĩnh, chỉ đọc của Link Mẫu 368 (trang SBT, Bảng điều phối, Văn Phòng 10 Link Con, báo cáo, Evidence).

Chạy lại đúng script dựng 368 (build_sbt_368_sandbox.py, cục bộ, không mạng, không chi phí, token chỉ trong bộ nhớ)
rồi chép phần HTML và JSON ra thư mục tĩnh kèm SHA256SUMS. Không chép tệp .sqlite (dữ liệu tạm). Không cấp ID mới.
Dịch vụ Sandbox phục vụ thư mục này tại /sbt-view/ khi CFPQ_MOUNT=1 (noindex), để Link Mẫu mở được trực tiếp mà
không cần token và không phụ thuộc dữ liệu /tmp của dịch vụ. SANDBOX PRACTICE GO • PRODUCTION NO GO.

    PYTHONPATH=. python scripts/export_linkmau_368_snapshot.py <thư mục mới>
"""

from __future__ import annotations

import hashlib
import html
import json
import pathlib
import re
import shutil
import sys
import tempfile

HOST = "368"
NOTE = "SANDBOX PRACTICE GO • PRODUCTION NO GO"
SECRETISH = re.compile(r"cfpa_|Bearer\s|PRIVATE KEY|sk_(live|test)_|ghp_|AKIA[0-9A-Z]{8}")
PAGES = (("index.html", "Trang Siêu Bộ Tam 368 • Dot"),
         ("board.html", "Bảng điều phối Team Siêu Bộ Tam và Tổng Team 111"),
         ("office.html", "Văn Phòng Làm Việc • 10 Link Con chức năng"))
DATA = ("manifest.json", "report_368.json", "office_368.json", "handoff_368.json")


def main(out: pathlib.Path) -> dict:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    import build_sbt_368_sandbox as b

    out = pathlib.Path(out)
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} đã có dữ liệu, không ghi đè")
    with tempfile.TemporaryDirectory() as tmp:
        src = pathlib.Path(tmp) / "b"
        manifest = b.main(src)
        (out / HOST).mkdir(parents=True)
        for name, _ in PAGES:
            shutil.copyfile(src / "site" / HOST / name, out / HOST / name)
        for name in DATA:
            shutil.copyfile(src / name, out / HOST / name)
    repo = pathlib.Path(__file__).resolve().parents[3]
    shutil.copyfile(repo / "styles.css", out / "styles.css")
    for p in out.rglob("*"):
        if p.is_file() and SECRETISH.search(p.read_text(encoding="utf-8", errors="ignore")):
            raise SystemExit(f"Từ chối: {p.name} có chuỗi giống bí mật")
    off = json.loads((out / HOST / "office_368.json").read_text(encoding="utf-8"))
    rows = "".join(f'<li><a href="{HOST}/{n}">{html.escape(t)}</a></li>' for n, t in PAGES)
    data = "".join(f'<li><a href="{HOST}/{n}">{n}</a></li>' for n in DATA)
    lc = "".join(f"<li>{x['so']} • {html.escape(x['ten'])}: {x['muc']} mục</li>" for x in off["link_con"])
    (out / "index.html").write_text(f"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>Link Mẫu 368 • Sandbox</title>
<link rel="stylesheet" href="styles.css"></head><body><main>
<p>{NOTE}</p><h1>Link Mẫu 368 • Dot</h1>
<p>Ảnh chụp tĩnh, chỉ đọc, dựng từ Backend SBT. Không cấp ID mới. Trạng thái: {html.escape(manifest.get("acceptance", ""))}.
Kết quả đạt vẫn chờ Human Governance.</p>
<h2>Trang</h2><ul>{rows}</ul>
<h2>10 Link Con chức năng</h2><ul>{lc}</ul>
<p>Link Con 7 (Kiểm Tra Chéo) để trống cho tới khi tác nhân thật khác nhánh kiểm.</p>
<h2>Evidence</h2><ul>{data}<li><a href="SHA256SUMS">SHA256SUMS</a></li></ul>
<p>Kiểm: tải các tệp rồi chạy sha256sum -c SHA256SUMS. Mã nguồn: sandbox/6789-quant-lab trong kho CFP.plus.</p>
</main></body></html>
""", encoding="utf-8")
    sums = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(out).as_posix()}"
            for p in sorted(out.rglob("*")) if p.is_file()]
    (out / "SHA256SUMS").write_text("\n".join(sums) + "\n", encoding="utf-8")
    return {"files": len(sums), "link_con": {x["so"]: x["muc"] for x in off["link_con"]},
            "acceptance": manifest.get("acceptance"), "note": NOTE}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    print(json.dumps(main(pathlib.Path(sys.argv[1])), ensure_ascii=False))
