"""6788 • Giám sát năng lực nhận việc của các Team SBT bằng phần mềm, báo theo sự kiện và tổng hợp mỗi giờ
(HG 22/12/2026 02:59Z: giám sát liên tục bằng phần mềm, không tiêu hao Token cho việc phần mềm tự làm được).

Mỗi chu kỳ (mặc định 5 giây) đọc GET /gw3/nang-luc (chỉ đọc, bản đồ của bộ giao việc), so với lần trước, chỉ ghi khi có
thay đổi:
  TEAM_MAT_NANG_LUC / TEAM_CO_NANG_LUC   Team SBT hết / có lại tác nhân nhận được việc (kèm lý do)
  LOAI_VIEC_KHONG_TEAM / LOAI_VIEC_CO_TEAM loại việc không còn / có lại Team nhận
  VIEC_KHONG_AI_NHAN                      việc chờ quá ngưỡng mà không tác nhân nào nhận được (kèm điều kiện trượt)
  VIEC_DA_CO_NGUOI_NHAN                   việc đó đã có người nhận được hoặc đã rời hàng chờ
  MAT_KET_NOI_GATEWAY / CO_LAI_KET_NOI_GATEWAY
Mỗi giờ ghi một tệp tổng hợp. Không gọi SI AI nào, không giao việc, không ghi gì lên Gateway, không in token.
Chỉ thư viện chuẩn Python (chạy được trên Lenovo không cần cài thêm).

Dùng: CFPQ_DOC_TOKEN=… python giam_sat_nang_luc.py --base https://cfp-forum-office-sandbox-p0.onrender.com/sbt-api \
          --ra <thư mục ngoài kho> [--chu-ky-s …] [--nguong-cho-s 60] [--mot-lan]
CFPQ_DOC_TOKEN là token tác nhân chỉ có quyền read do Human Governance cấp; không dùng token vận hành CFPQ_API_TOKEN.
Chu kỳ mặc định: 5 giây với localhost; 300 giây (tối thiểu 60) với Sandbox Render để gói free không bị giữ thức liên tục.
Không đi theo chuyển hướng HTTP, nên Authorization không bao giờ bị gửi sang host khác.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.request
from typing import Callable

from urllib.parse import urlsplit

SANDBOX_HOSTS = {"cfp-forum-office-sandbox-p0.onrender.com"}     # cùng danh sách với kiem_tuyen_si_ai.py


def base_ok(base: str) -> bool:
    """Chỉ Sandbox Render qua https:443 hoặc localhost; không userinfo, query, fragment (không import cfpq: chạy
    được trên máy chỉ có Python chuẩn)."""
    u = urlsplit(base.strip())
    if u.username or u.password or u.query or u.fragment:
        return False
    if u.scheme == "https" and u.hostname in SANDBOX_HOSTS and u.port in (None, 443):
        return True
    return u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost")


def tom_tat(b: dict | None) -> dict:
    """Rút gọn bản đồ thành trạng thái so sánh được (không giữ payload, không giữ token)."""
    if b is None:
        return {"ket_noi": False}
    team = {}
    for t in b.get("team", []):
        ly = sorted({x for ds in t.get("nhanh", {}).values() for w in ds for x in w.get("ly_do", [])})
        team[t["sbt_id"]] = {"nhan": bool(t.get("nhan_viec_duoc")), "ly_do": ly}
    viec = {v["task_id"]: {"kind": v["kind"], "owner": v["owner_sbt"], "cho": v.get("cho_giay", 0),
                           "so_nhan": v.get("so_nguoi_nhan_duoc", 0), "truot": v.get("truot_dieu_kien", {})}
            for v in b.get("viec_cho", [])}
    return {"ket_noi": True, "team": team, "kind": {k: len(v) for k, v in b.get("theo_kind", {}).items()},
            "viec": viec, "tong": b.get("tong", {})}


def so_sanh(truoc: dict, sau: dict, nguong_cho_s: float, da_bao: set) -> list[dict]:
    """Sự kiện từ hai trạng thái liên tiếp. `da_bao` giữ các việc đã báo VIEC_KHONG_AI_NHAN (báo một lần)."""
    ev = []
    if truoc.get("ket_noi", True) != sau["ket_noi"]:
        ev.append({"su_kien": "CO_LAI_KET_NOI_GATEWAY" if sau["ket_noi"] else "MAT_KET_NOI_GATEWAY"})
    if not sau["ket_noi"]:
        return ev
    t0, t1 = truoc.get("team", {}), sau["team"]
    for sid in sorted(set(t0) | set(t1)):
        a, b = t0.get(sid, {}).get("nhan", False), t1.get(sid, {}).get("nhan", False)
        if a and not b:
            ev.append({"su_kien": "TEAM_MAT_NANG_LUC", "sbt_id": sid, "ly_do": t1.get(sid, {}).get("ly_do", ["roi_khoi"])})
        elif b and not a:
            ev.append({"su_kien": "TEAM_CO_NANG_LUC", "sbt_id": sid})
    k0, k1 = truoc.get("kind", {}), sau["kind"]
    for k in sorted(set(k0) | set(k1)):
        if k0.get(k, 0) and not k1.get(k, 0):
            ev.append({"su_kien": "LOAI_VIEC_KHONG_TEAM", "kind": k})
        elif k1.get(k, 0) and not k0.get(k, 0):
            ev.append({"su_kien": "LOAI_VIEC_CO_TEAM", "kind": k, "so_team": k1[k]})
    for tid, v in sorted(sau["viec"].items()):
        if v["so_nhan"] == 0 and v["cho"] >= nguong_cho_s and tid not in da_bao:
            da_bao.add(tid)
            ev.append({"su_kien": "VIEC_KHONG_AI_NHAN", "task_id": tid, "kind": v["kind"], "owner_sbt": v["owner"],
                       "cho_giay": v["cho"], "truot_dieu_kien": v["truot"]})
    for tid in sorted(da_bao):
        v = sau["viec"].get(tid)
        if v is None or v["so_nhan"] > 0:
            da_bao.discard(tid)
            ev.append({"su_kien": "VIEC_DA_CO_NGUOI_NHAN", "task_id": tid,
                       "ly_do": "roi_hang_cho" if v is None else "co_nguoi_nhan"})
    return ev


def _ghi_nguyen_tu(p: pathlib.Path, s: str) -> None:
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(s, encoding="utf-8")
    os.replace(tmp, p)


class GiamSat:
    def __init__(self, doc: Callable[[], dict | None], ra: pathlib.Path, nguong_cho_s: float = 60.0,
                 clock: Callable[[], float] = time.time):
        self.doc, self.ra, self.nguong, self.clock = doc, ra, nguong_cho_s, clock
        self.truoc: dict = {}
        self.da_bao: set = set()
        self.gio = None
        self.dem: dict[str, int] = {}
        ra.mkdir(parents=True, exist_ok=True)

    def luot(self) -> list[dict]:
        now = self.clock()
        sau = tom_tat(self.doc())
        ev = so_sanh(self.truoc, sau, self.nguong, self.da_bao)
        if ev:
            with open(self.ra / "su-kien.jsonl", "a", encoding="utf-8") as f:
                for e in ev:
                    f.write(json.dumps({"luc": round(now, 3), **e}, ensure_ascii=False, sort_keys=True) + "\n")
                    self.dem[e["su_kien"]] = self.dem.get(e["su_kien"], 0) + 1
        gio = time.strftime("%Y%m%dT%H", time.gmtime(now))
        if self.gio is not None and gio != self.gio:
            self.tong_hop(self.gio)
        self.gio = gio
        if sau["ket_noi"]:
            _ghi_nguyen_tu(self.ra / "hien-tai.json",
                           json.dumps({"luc": round(now, 3), **sau["tong"]}, ensure_ascii=False, sort_keys=True))
        self.truoc = sau
        return ev

    def tong_hop(self, gio: str) -> None:
        t = self.truoc
        body = {"gio_utc": gio, "ket_noi_gateway": t.get("ket_noi", False), "tong": t.get("tong", {}),
                "team_nhan_duoc": sorted(k for k, v in t.get("team", {}).items() if v["nhan"]),
                "team_khong_nhan_duoc": sorted(k for k, v in t.get("team", {}).items() if not v["nhan"]),
                "su_kien_trong_gio": dict(sorted(self.dem.items())), "viec_dang_bao_khong_ai_nhan": len(self.da_bao),
                "si_ai_da_goi": 0}
        _ghi_nguyen_tu(self.ra / f"tong-hop-{gio}Z.json", json.dumps(body, ensure_ascii=False, indent=1, sort_keys=True))
        self.dem = {}


class _KhongChuyenHuong(urllib.request.HTTPRedirectHandler):
    """87783 22/12: urllib mặc định đi theo chuyển hướng và mang Authorization theo; ở đây mọi 3xx là lỗi."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_MO = urllib.request.build_opener(_KhongChuyenHuong)
CHU_KY_RENDER_S, CHU_KY_RENDER_MIN_S, CHU_KY_CUC_BO_S = 300.0, 60.0, 5.0


def chu_ky(base: str, yeu_cau: float | None) -> float:
    if urlsplit(base.strip()).hostname in SANDBOX_HOSTS:
        return max(CHU_KY_RENDER_MIN_S, yeu_cau if yeu_cau is not None else CHU_KY_RENDER_S)
    return max(1.0, yeu_cau if yeu_cau is not None else CHU_KY_CUC_BO_S)


def doc_http(base: str, token: str, timeout_s: float = 30.0) -> Callable[[], dict | None]:
    def doc():
        req = urllib.request.Request(base.rstrip("/") + "/gw3/nang-luc", headers={"Authorization": f"Bearer {token}"})
        try:
            with _MO.open(req, timeout=timeout_s) as r:   # noqa: S310 (host đã kiểm base_ok; không theo 3xx)
                return json.loads(r.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ValueError, OSError):
            return None
    return doc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--ra", required=True)
    ap.add_argument("--chu-ky-s", type=float, default=None)
    ap.add_argument("--nguong-cho-s", type=float, default=60.0)
    ap.add_argument("--mot-lan", action="store_true")
    a = ap.parse_args(argv)
    if not base_ok(a.base):
        print("Địa chỉ không phải Sandbox được phép: dừng", file=sys.stderr)
        return 5
    tok = os.environ.get("CFPQ_DOC_TOKEN", "").strip()
    if not tok:
        print("Thiếu token tác nhân chỉ đọc trong biến môi trường CFPQ_DOC_TOKEN (không dùng token vận hành)",
              file=sys.stderr)
        return 4
    gs = GiamSat(doc_http(a.base.strip(), tok), pathlib.Path(a.ra), a.nguong_cho_s)
    while True:
        for e in gs.luot():
            print(json.dumps(e, ensure_ascii=False))
        if a.mot_lan:
            return 0
        time.sleep(chu_ky(a.base, a.chu_ky_s))


if __name__ == "__main__":
    raise SystemExit(main())
