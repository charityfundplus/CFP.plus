"""Mở Văn Phòng trên Diễn Đàn Sandbox cho ID đủ điều kiện làm chủ nhà (HG 20/12/2026 mục 4, 5, 10).

Chỉ chạy sau khi 87783 PASS bản Diễn Đàn có /api/office/hosts và bản đó đã deploy lên Render Sandbox.
- Đăng nhập bằng tài khoản governance của Sandbox (biến môi trường từ GitHub Secrets; không in, không ghi ra tệp).
- Chỉ mở ID có trong /api/office/hosts (danh mục Backend); ID đã có Văn Phòng → bỏ qua (409). Không cấp ID mới.
- Ghi Evidence JSON: ID, mã HTTP, trạng thái. Không ghi email, mật khẩu, cookie.

    BASE=https://cfp-forum-office-sandbox-p0.onrender.com python scripts/forum_mo_van_phong.py --ids 368 691181 --out mo-van-phong.json
    BASE=... python scripts/forum_mo_van_phong.py --lo 20     # lô kế tiếp: 20 ID đủ điều kiện chưa có Văn Phòng

Chỉ gửi mật khẩu tới đúng địa chỉ Sandbox: https://cfp-forum-office-sandbox-p0.onrender.com (khớp đúng tên máy,
không userinfo, không đường dẫn/truy vấn), hoặc http://127.0.0.1 / http://localhost khi thử cục bộ. Khác → dừng.

Chạy trực tiếp (không cần workflow; workflow_dispatch chỉ chạy được khi tệp workflow nằm trên main, mà main đang khóa):
người giữ tài khoản governance Sandbox chạy trên máy mình, mật khẩu gõ ẩn, không lưu, không in:

    pip install httpx==0.28.1
    SMOKE_GOV_EMAIL=<email governance Sandbox> python scripts/forum_mo_van_phong.py --hoi-mat-khau --ids 368 691181
    SMOKE_GOV_EMAIL=<email governance Sandbox> python scripts/forum_mo_van_phong.py --hoi-mat-khau --lo 20
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

import getpass
from urllib.parse import urlsplit

import httpx

SANDBOX_HOST = "cfp-forum-office-sandbox-p0.onrender.com"
LOCAL_HOSTS = {"127.0.0.1", "localhost"}


def base_ok(base: str) -> bool:
    """True chỉ khi base đúng là Diễn Đàn Sandbox (https, đúng tên máy, cổng mặc định) hoặc máy cục bộ (http)."""
    try:
        u = urlsplit(base)
        port = u.port  # ValueError nếu cổng sai dạng
    except ValueError:
        return False
    if u.username is not None or u.password is not None or "@" in u.netloc:
        return False
    if u.path not in ("", "/") or u.query or u.fragment:
        return False
    host = (u.hostname or "").lower()
    if u.scheme == "https" and host == SANDBOX_HOST and port in (None, 443):
        return True
    return u.scheme == "http" and host in LOCAL_HOSTS


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--ids", nargs="+")
    g.add_argument("--lo", type=int, help="mở N ID đủ điều kiện kế tiếp chưa có Văn Phòng (1–50)")
    ap.add_argument("--out", default="mo-van-phong.json")
    ap.add_argument("--hoi-mat-khau", action="store_true", help="gõ mật khẩu governance ẩn (không cần biến môi trường)")
    a = ap.parse_args()
    # Bỏ khoảng trắng đầu/cuối trước khi kiểm (87783 trên 9c3125f); base_ok vẫn kiểm chặt chuỗi đã làm sạch.
    base = os.environ.get("BASE", "https://cfp-forum-office-sandbox-p0.onrender.com").strip().rstrip("/")
    if not base_ok(base):
        print("BASE không phải địa chỉ Diễn Đàn Sandbox — không gửi mật khẩu, dừng.")
        return 5
    if a.lo is not None and not 1 <= a.lo <= 50:
        print("--lo phải từ 1 đến 50.")
        return 2
    email = os.environ.get("SMOKE_GOV_EMAIL", "")
    pw = os.environ.get("SMOKE_GOV_PASSWORD") or os.environ.get("SMOKE_PASSWORD", "")
    if not pw and a.hoi_mat_khau and base_ok(base):
        pw = getpass.getpass("Mật khẩu governance Sandbox (gõ ẩn): ")
    if not email or not pw:
        print("Thiếu SMOKE_GOV_EMAIL hoặc mật khẩu governance (SMOKE_GOV_PASSWORD/SMOKE_PASSWORD) — không mở gì.")
        return 2
    out = {"base": base, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "results": []}
    with httpx.Client(base_url=base, timeout=60, follow_redirects=False,
                      headers={"Origin": base, "X-CFP-Forum": "1"}) as c:
        hosts = c.get("/api/office/hosts")
        if hosts.status_code != 200:
            print(f"/api/office/hosts trả {hosts.status_code}: bản deploy chưa có danh mục chủ nhà — dừng.")
            return 3
        eligible = {h["id"]: h for h in hosts.json()["hosts"]}
        ids = a.ids or [h["id"] for h in hosts.json()["hosts"] if not h["office"]][:a.lo]
        r = c.post("/api/auth/login", json={"email": email, "password": pw})
        if r.status_code != 200:
            print(f"Đăng nhập governance thất bại (HTTP {r.status_code}) — dừng.")
            return 4
        for cid in ids:
            if cid not in eligible:
                out["results"].append({"id": cid, "status": "khong_du_dieu_kien", "http": None})
                continue
            if eligible[cid]["office"]:
                out["results"].append({"id": cid, "status": "da_co", "http": None})
                continue
            r = c.post("/api/office/offices", json={"canonical_id": cid, "platform": "CFP+ Sandbox",
                                                    "specialties": "Văn Phòng chủ nhà (HG 20/12/2026)"})
            out["results"].append({"id": cid, "http": r.status_code,
                                   "status": {201: "da_mo", 409: "da_co"}.get(r.status_code, "loi"),
                                   "office_link": f"/_internal/office/{cid}/" if r.status_code in (201, 409) else None})
        after = c.get("/api/office/hosts").json()
        out["after"] = {"eligible": after["eligible"], "with_office": after["with_office"]}
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False))
    return 0 if all(x["status"] in ("da_mo", "da_co") for x in out["results"]) else 1


if __name__ == "__main__":
    sys.exit(main())
