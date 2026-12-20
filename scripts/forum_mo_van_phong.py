"""Mở Văn Phòng trên Diễn Đàn Sandbox cho ID đủ điều kiện làm chủ nhà (HG 20/12/2026 mục 4, 5, 10).

Chỉ chạy sau khi 87783 PASS bản Diễn Đàn có /api/office/hosts và bản đó đã deploy lên Render Sandbox.
- Đăng nhập bằng tài khoản governance của Sandbox (biến môi trường từ GitHub Secrets; không in, không ghi ra tệp).
- Chỉ mở ID có trong /api/office/hosts (danh mục Backend); ID đã có Văn Phòng → bỏ qua (409). Không cấp ID mới.
- Ghi Evidence JSON: ID, mã HTTP, trạng thái. Không ghi email, mật khẩu, cookie.

    BASE=https://cfp-forum-office-sandbox-p0.onrender.com python scripts/forum_mo_van_phong.py --ids 368 691181 --out mo-van-phong.json
    BASE=... python scripts/forum_mo_van_phong.py --lo 20     # lô kế tiếp: 20 ID đủ điều kiện chưa có Văn Phòng

Chỉ gửi mật khẩu tới đúng địa chỉ Sandbox (SANDBOX_HOSTS); địa chỉ khác → dừng trước khi đăng nhập.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

import httpx

SANDBOX_HOSTS = ("https://cfp-forum-office-sandbox-p0.onrender.com", "http://127.0.0.1:", "http://localhost:")


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--ids", nargs="+")
    g.add_argument("--lo", type=int, help="mở N ID đủ điều kiện kế tiếp chưa có Văn Phòng (1–50)")
    ap.add_argument("--out", default="mo-van-phong.json")
    a = ap.parse_args()
    base = os.environ.get("BASE", "https://cfp-forum-office-sandbox-p0.onrender.com").rstrip("/")
    if not base.startswith(SANDBOX_HOSTS):
        print("BASE không phải địa chỉ Diễn Đàn Sandbox — không gửi mật khẩu, dừng.")
        return 5
    if a.lo is not None and not 1 <= a.lo <= 50:
        print("--lo phải từ 1 đến 50.")
        return 2
    email = os.environ.get("SMOKE_GOV_EMAIL", "")
    pw = os.environ.get("SMOKE_GOV_PASSWORD") or os.environ.get("SMOKE_PASSWORD", "")
    if not email or not pw:
        print("Thiếu SMOKE_GOV_EMAIL hoặc mật khẩu governance (SMOKE_GOV_PASSWORD/SMOKE_PASSWORD) — không mở gì.")
        return 2
    out = {"base": base, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "results": []}
    with httpx.Client(base_url=base, timeout=60, headers={"Origin": base, "X-CFP-Forum": "1"}) as c:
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
