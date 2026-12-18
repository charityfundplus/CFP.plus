"""P6c • Gateway 3.0 đường gộp lô: cùng luật và cùng chuỗi kiểm toán từng việc, ít giao dịch hơn.

Chạy trên SQLite ở đây; tests/test_p6_gw3_pg.py nhập lại toàn bộ để chạy trên PostgreSQL.
Ngưỡng 24.900 việc < 60 giây giữ nguyên như bài gốc; bài gốc (đường từng việc) không đổi."""

import time

import pytest

from cfpq.gw3 import Gateway3, GatewayError, drain
from cfpq.gw3.worker import drain_batch

BR = ("6789", "6788", "6776")


class _Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


def _workers(gw, cap=16):
    for b in BR:
        gw.register_worker(f"{b}-w", b, b, ["selftest"], max_leases=cap)


def _items(n, start=0):
    return [{"kind": "selftest", "owner_sbt": "6789", "payload": {"seed": i}, "idem_key": f"{i:05d}"}
            for i in range(start, start + n)]


def test_gw3_batch_throughput_24900_tasks():
    gw = Gateway3()
    _workers(gw)
    t = time.perf_counter()
    items = _items(24_900)
    for i in range(0, len(items), 2500):
        gw.submit_many(items[i:i + 2500])
    assert drain_batch(gw, [f"{b}-w" for b in BR]) == 24_900
    elapsed = time.perf_counter() - t
    assert gw.status()["counts"]["REVIEW_REQUIRED"] == 24_900 and gw.verify_audit()["entries"] == 3 + 24_900 * 3
    assert gw.verify_audit()["ok"]
    assert elapsed < 60


def test_batch_and_single_paths_leave_same_state_and_events():
    def run(batch):
        gw = Gateway3(clock=_Clock())
        _workers(gw, cap=4)
        if batch:
            gw.submit_many(_items(30))
            assert drain_batch(gw, [f"{b}-w" for b in BR], n=4) == 30
        else:
            for it in _items(30):
                gw.submit(it["kind"], it["owner_sbt"], it["payload"], idem_key=it["idem_key"])
            assert drain(gw, [f"{b}-w" for b in BR]) == 30
        ev = {}
        for r in gw.db.execute("SELECT event, COUNT(*) c FROM audit GROUP BY event"):
            ev[r["event"]] = r["c"]
        tasks = {r["idem_key"]: (r["status"], r["fence"], r["executor_sbt"] is not None)
                 for r in gw.db.execute("SELECT * FROM tasks")}
        assert gw.verify_audit()["ok"]
        return ev, tasks
    assert run(True) == run(False)


def test_submit_many_idempotent_and_blocks_overlap():
    gw = Gateway3()
    _workers(gw)
    first = gw.submit_many(_items(3))
    assert [r["duplicate"] for r in first] == [False] * 3
    again = gw.submit_many(_items(3) + [{"kind": "selftest", "owner_sbt": "6789", "payload": {"seed": 1},
                                         "idem_key": "khac"}, _items(1, 7)[0], _items(1, 7)[0]])
    assert [r["task_id"] for r in again[:3]] == [r["task_id"] for r in first] and all(r["duplicate"] for r in again[:3])
    assert again[3]["status"] == "REJECTED" and "OVERLAP" in again[3]["error"]      # cùng nội dung đang chạy
    assert again[4]["duplicate"] is False and again[5] == {**again[4], "duplicate": True}
    assert gw.status()["counts"]["QUEUED"] == 4
    assert gw.db.execute("SELECT COUNT(*) FROM audit WHERE event='TASK_SUBMITTED'").fetchone()[0] == 4


def test_submit_many_checks_ids_and_size():
    gw = Gateway3(known_ids=lambda i: i in {"6789"})
    with pytest.raises(GatewayError, match="danh mục"):
        gw.submit_many([{"kind": "selftest", "owner_sbt": "9999999", "payload": {}}])
    with pytest.raises(GatewayError, match="ID Số"):
        gw.submit_many([{"kind": "selftest", "owner_sbt": "abc", "payload": {}}])
    with pytest.raises(GatewayError, match="Số mục"):
        gw.submit_many([])
    assert gw.status()["counts"]["QUEUED"] == 0                         # lỗi ở một mục: không nhận mục nào


def test_claim_many_respects_max_leases_branch_and_fence():
    gw = Gateway3()
    gw.register_worker("a", "6789", "6789", ["selftest"], max_leases=3)
    gw.submit_many(_items(5) + [{"kind": "selftest", "owner_sbt": "6789", "payload": {"seed": 99},
                                 "branch": "6788", "idem_key": "nhanh-khac"}])
    got = gw.claim_many("a", 16)
    assert len(got) == 3 and all(t["fence"] == 1 for t in got)
    assert gw.claim_many("a", 16) == []                                 # đã đủ max_leases
    assert all(t["branch"] in (None, "6789") for t in got)
    with pytest.raises(GatewayError, match="chưa đăng ký"):
        gw.claim_many("ma", 1)


def test_complete_many_rejects_stale_fence_and_other_owner_with_audit():
    clock = _Clock()
    gw = Gateway3(clock=clock, lease_s=10.0)
    gw.register_worker("a", "6789", "6789", ["selftest"], max_leases=4)
    gw.register_worker("b", "6788", "6788", ["selftest"], max_leases=4)
    gw.submit_many(_items(3))
    t = gw.claim_many("a", 3)
    res = {"value": 1, "all_checks_pass": True}
    out = gw.complete_many("a", [(t[0]["task_id"], res, t[0]["fence"]),
                                 (t[1]["task_id"], res, t[1]["fence"] + 5),       # fence giả
                                 (t[0]["task_id"], res, t[0]["fence"])])          # nộp lặp
    assert out[0] == "REVIEW_REQUIRED" and "STALE_FENCE" in out[1] and "NOT_LEASED" in out[2]
    assert "NOT_LEASE_OWNER" in gw.complete_many("b", [(t[2]["task_id"], res, t[2]["fence"])])[0]
    ev = {r["event"]: r["c"] for r in gw.db.execute("SELECT event, COUNT(*) c FROM audit GROUP BY event")}
    assert ev["TASK_RESULT"] == 1 and ev["STALE_RESULT_REJECTED"] == 1 and ev["RESULT_REJECTED"] == 2
    assert gw.task(t[1]["task_id"])["status"] == "LEASED" and gw.verify_audit()["ok"]


def test_batch_reaps_expired_leases_like_single_path():
    clock = _Clock()
    gw = Gateway3(clock=clock, lease_s=10.0, backoff_s=0.0)
    gw.register_worker("a", "6789", "6789", ["selftest"], max_leases=2)
    gw.register_worker("b", "6789", "6789", ["selftest"], max_leases=2)
    gw.submit_many(_items(2))
    old = gw.claim_many("a", 2)
    clock.t += 11
    new = gw.claim_many("b", 2)                                         # tự thu hồi lease quá hạn rồi giao lại
    assert {t["task_id"] for t in new} == {t["task_id"] for t in old} and all(t["fence"] == 2 for t in new)
    out = gw.complete_many("a", [(t["task_id"], {"v": 1}, t["fence"]) for t in old])
    assert all("STALE_FENCE" in o or "NOT_LEASE_OWNER" in o for o in out)
    assert gw.db.execute("SELECT COUNT(*) FROM audit WHERE event='LEASE_EXPIRED'").fetchone()[0] == 2
