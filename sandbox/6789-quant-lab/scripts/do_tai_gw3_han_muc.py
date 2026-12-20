"""Đo tải Gateway 3.0 (scripts/do_tai_gw3_han_muc.py) (SQLite tệp, một tiến trình): claim+complete với và không có han_muc, ở các cỡ audit khác nhau.
Chỉ đo chi phí máy chủ của Gateway, KHÔNG phải năng lực thực tế của một SBT/SI AI (thời gian làm việc thật nằm ngoài)."""
import json, sys, tempfile, time, pathlib
sys.path.insert(0, sys.argv[1] if len(sys.argv) > 1 else str(pathlib.Path(__file__).resolve().parents[1]))
from cfpq.gw3.core import Gateway3

HM = {"mac_dinh_sbt": {"viec_moi_gio": 10**6, "dong_thoi": 4},
      "nhanh": {b: {"viec_moi_gio": 10**6, "dong_thoi": 32} for b in ("6789", "6788", "6776")}}

def run(hm, n, prefill):
    d = tempfile.mkdtemp()
    gw = Gateway3(str(pathlib.Path(d) / "g.db"), lease_s=600, han_muc=hm)
    for k in range(10):
        gw.register_worker(f"w{k}", str(368 + k), ("6789", "6788", "6776")[k % 3], ["selftest"], max_leases=4)
    if prefill:                                  # audit TASK_LEASED trong 60 phút gần nhất
        for a in range(0, prefill, 5000):
            gw.submit_many([{"kind": "selftest", "owner_sbt": "368", "payload": {"p": i}} for i in range(a, min(a + 5000, prefill))])
        for k in range(prefill // 4):
            got = gw.claim_many(f"w{k % 10}", 4)
            gw.complete_many(f"w{k % 10}", [(t["task_id"], {"ok": 1}, t["fence"]) for t in got])
    gw.submit_many([{"kind": "selftest", "owner_sbt": "368", "payload": {"q": i}} for i in range(n)])
    t0 = time.perf_counter(); done = 0
    while done < n:
        for k in range(10):
            t = gw.claim(f"w{k}")
            if t:
                gw.complete(t["task_id"], f"w{k}", {"ok": 1}, fence=t["fence"]); done += 1
    dt = time.perf_counter() - t0
    return {"han_muc": hm is not None, "audit_truoc": prefill, "viec": n, "giay": round(dt, 3),
            "viec_moi_giay": round(n / dt, 1), "ms_moi_viec": round(1000 * dt / n, 3)}

out = [run(h, 2000, p) for p in (0, 5000, 20000) for h in (None, HM)]
print(json.dumps(out, ensure_ascii=False, indent=1))
