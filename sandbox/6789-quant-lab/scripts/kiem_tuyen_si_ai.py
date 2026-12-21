"""6788 • Kiểm tuyến SI AI trên Sandbox thật (Gateway 3.0 qua HTTP). Chỉ Sandbox, không Production.

Dùng:  python scripts/kiem_tuyen_si_ai.py --base https://cfp-forum-office-sandbox-p0.onrender.com/sbt-api \
           --ra <thư mục Evidence ngoài kho> [--tuyen A7-gpt ...] [--han-s 120]

Token KHÔNG bao giờ nằm trong lệnh, tệp cấu hình hay Evidence. Người vận hành đặt biến môi trường (tên trong
config/tuyen_si_ai_6788.json): token của từng tác nhân, token bên giao việc (quyền propose), token người kiểm 87783
(reviewer), token đọc của người vận hành. Tuyến chưa có token → CHUA_KET_NOI, không giao việc.
Chế độ này chỉ quan sát: tác nhân thật tự nhận, làm và nộp; bộ kiểm giao một việc thử có nonce và chờ tới hạn.
Thoát 0 khi mọi tuyến được kiểm đều HOAT_DONG, 3 khi có tuyến chưa đạt, 5 khi địa chỉ không phải Sandbox.
"""
import argparse
import hashlib
import json
import os
import pathlib
import sys
import time
from urllib.parse import urlsplit

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cfpq.gw3.tuyen import kiem_tuyen  # noqa: E402

SANDBOX_HOSTS = {"cfp-forum-office-sandbox-p0.onrender.com"}


def base_ok(base: str) -> bool:
    u = urlsplit(base.strip())
    if u.username or u.password or u.query or u.fragment:
        return False
    if u.scheme == "https" and u.hostname in SANDBOX_HOSTS and (u.port in (None, 443)):
        return True
    return u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--ra", required=True)
    ap.add_argument("--cau-hinh", default=str(ROOT / "config" / "tuyen_si_ai_6788.json"))
    ap.add_argument("--tuyen", nargs="*", default=None)
    ap.add_argument("--han-s", type=float, default=120.0)
    a = ap.parse_args(argv)
    base = a.base.strip().rstrip("/")
    if not base_ok(base):
        print("Địa chỉ không phải Sandbox được phép: dừng", file=sys.stderr)
        return 5
    ra = pathlib.Path(a.ra).resolve()
    if ROOT.parents[1].resolve() in ra.parents:
        print("Thư mục Evidence phải nằm ngoài kho mã", file=sys.stderr)
        return 5
    cfg = json.loads(pathlib.Path(a.cau_hinh).read_text(encoding="utf-8"))
    env = cfg["bien_moi_truong"]
    import httpx
    out = []
    with httpx.Client(base_url=base, timeout=90.0, follow_redirects=False) as c:
        for t in cfg["tuyen_gateway"]:
            if a.tuyen and t["agent_id"] not in a.tuyen:
                continue
            mk = os.environ.get(t.get("bien_mission", env["mission_key"]), "").strip() or None
            ev = kiem_tuyen(c, {**t, "mission_key": mk},
                            token_tac_nhan=os.environ.get(t["bien_token"], "").strip() or None,
                            token_giao=os.environ.get(env["token_giao"], "").strip() or None,
                            token_kiem=os.environ.get(env["token_kiem"], "").strip() or None,
                            token_doc=os.environ.get(env["token_doc"], "").strip() or None,
                            han_s=a.han_s)
            out.append(ev)
            print(f"{t['agent_id']}: {ev['ket_luan']}")
    ra.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    body = json.dumps({"base_host": urlsplit(base).hostname, "luc": stamp, "tuyen": out}, ensure_ascii=False,
                      indent=1, sort_keys=True)
    p = ra / f"kiem-tuyen-si-ai-{stamp}.json"
    p.write_text(body, encoding="utf-8")
    (ra / (p.name + ".sha256")).write_text(hashlib.sha256(body.encode()).hexdigest() + "  " + p.name + "\n")
    return 0 if out and all(e["ket_luan"] == "HOAT_DONG" for e in out) else 3


if __name__ == "__main__":
    raise SystemExit(main())
