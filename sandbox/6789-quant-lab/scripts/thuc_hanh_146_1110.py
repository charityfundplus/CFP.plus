"""Thực hành Sandbox (HG 21/12/2026 00:38Z, mục 8–10): Văn Phòng 146 ID chủ nhà nhận việc của 1.110 SBT nền qua bộ
giao việc Gateway 3.0, đo tốc độ thật. Chạy trong bộ nhớ (SQLite :memory:), việc selftest, tác nhân giả lập trong
tiến trình: không bật Worker thật, không token, không mạng, không ghi CSDL nào, không cấp ID.

- 146 tác nhân giả lập, mỗi ID chủ nhà một tác nhân (luật chủ nhà như /van-phong-146/), gửi nhịp tim.
- 1.110 việc, mỗi ID nền một việc: 10 Chương (0–9), 100 Con (00–99), 1.000 Cháu (000–999), đúng cây /nen-1110/.
- Bộ giao việc chọn: chủ nhà (nếu ID nền là ID chủ nhà) → dự phòng cùng Chương → cùng Nhóm; giao → nhận → thực thi →
  kiểm chứng độc lập (người kiểm khác Chương) → phản hồi. Một phần tác nhân được cho "mất liên lạc" để thử dự phòng.

    PYTHONPATH=. python scripts/thuc_hanh_146_1110.py <thư_mục_ra_mới> [--mat-lien-lac 10]
"""

from __future__ import annotations

import collections
import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cfpq.gw3.core import Gateway3  # noqa: E402
from cfpq.gw3.dispatch import Dispatcher  # noqa: E402
from cfpq.gw3.worker import KINDS  # noqa: E402
from cfpq.sbt import catalog  # noqa: E402

HG_HOST_NO_PAGE = {"368"}


def nen_1110() -> list[str]:
    return [str(d) for d in range(10)] + [f"{i:02d}" for i in range(100)] + [f"{i:03d}" for i in range(1000)]


def run(n_down: int = 10) -> dict:
    cat = catalog.build(ROOT.parents[1])
    hosts = sorted((i for i, c in cat.items() if not c["conflict_range"] and (c["has_page"] or i in HG_HOST_NO_PAGE)),
                   key=lambda x: (len(x), x))
    gw = Gateway3(":memory:", lease_s=60.0)
    d = Dispatcher(gw, hb_ttl_s=15.0, accept_s=5.0)
    for h in hosts:
        gw.register_worker(f"vp-{h}", h, "6789", ["selftest"], max_leases=16)
    down = set(hosts[::max(1, len(hosts) // max(1, n_down))][:n_down]) if n_down else set()
    for h in hosts:
        if h not in down:
            d.heartbeat(f"vp-{h}", {"ram_mb": 1024})
    t0 = time.perf_counter()
    tiers, by_ch, lat = collections.Counter(), collections.Counter(), []
    to_down = 0
    for i, sid in enumerate(nen_1110()):
        s0 = time.perf_counter()
        r = d.submit("selftest", sid, {"seed": i, "params": {"id_nen": sid}})
        t = gw.task(r["task_id"])
        if t["status"] != "LEASED":
            continue
        lat.append((time.perf_counter() - s0) * 1000)
        ev = gw.db.execute("SELECT data FROM audit WHERE task_id=? AND event='TASK_LEASED' ORDER BY seq DESC LIMIT 1",
                           (t["task_id"],)).fetchone()
        tiers[json.loads(ev["data"])["tier"]] += 1
        by_ch[sid[0]] += 1
        to_down += t["executor_sbt"] in down
        d.accept(t["task_id"], t["executor"], t["fence"])
        res = KINDS["selftest"](t["payload"]["params"], t["payload"]["seed"])
        gw.complete(t["task_id"], t["executor"], res, fence=t["fence"])
        rv = next(h for h in hosts if h not in down and h[0] != t["executor_sbt"][0] and h != sid)
        gw.review(t["task_id"], f"vp-{rv}", "PASS", "thực hành Sandbox")
    total_s = time.perf_counter() - t0
    st = gw.status()
    lat.sort()
    pct = lambda q: round(lat[min(len(lat) - 1, int(q * len(lat)))], 2) if lat else None  # noqa: E731
    return {"thuc_hanh": "Sandbox • trong bộ nhớ • tác nhân giả lập • không Worker thật • không tự ACK",
            "id_chu_nha": len(hosts), "mat_lien_lac_gia_lap": sorted(down), "id_nen": 1110,
            "viec_giao_duoc": sum(tiers.values()), "giao_cho_tac_nhan_mat_lien_lac": to_down,
            "theo_bac": dict(tiers), "theo_chuong": dict(sorted(by_ch.items())),
            "trang_thai_cuoi": st["counts"], "nhat_ky_toan_ven": st["audit"]["ok"],
            "thoi_gian_s": round(total_s, 2), "viec_moi_giay": round(sum(tiers.values()) / total_s, 1),
            "tre_giao_ms": {"p50": pct(.5), "p95": pct(.95), "max": round(lat[-1], 2) if lat else None},
            "phan_hoi_mau": gw.feedback(f"vp-{hosts[0]}", 1)}


if __name__ == "__main__":
    out = pathlib.Path(sys.argv[1])
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} đã có dữ liệu, không ghi đè")
    n = int(sys.argv[sys.argv.index("--mat-lien-lac") + 1]) if "--mat-lien-lac" in sys.argv else 10
    rep = run(n)
    out.mkdir(parents=True, exist_ok=True)
    (out / "thuc_hanh_146_1110.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in rep.items() if k != "phan_hoi_mau"}, ensure_ascii=False, indent=1))
