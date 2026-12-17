"""P0 • Gateway 3.0 • hai lỗi 87788 tìm ra, 87783 xác nhận (17/12/2026).

F1 • Nhận nhầm kết quả cũ: tiến trình treo của lần giao trước (cùng worker_id) nộp kết quả sau khi việc đã giao lại.
F2 • Việc kẹt ở LEASED khi tác nhân chết: claim() không tự thu hồi lease quá hạn, chỉ /gw3/reap mới thu hồi.

Sửa bằng fencing token theo cùng cách gói sqz đã làm (sqz/store.py: cột fence tăng mỗi lần nhận, finish phải đúng fence,
claim tự xếp lại lease quá hạn). Mỗi phép thử dưới đây tái hiện đúng kịch bản trong tests/test_findings_gw3.py của 87788
và khẳng định hành vi ĐÚNG: trên mã trước khi sửa, các phép thử này đỏ.
"""
import sqlite3

import pytest
from fastapi.testclient import TestClient

from cfpq.gw3.core import Gateway3, GatewayError
from cfpq.gw3.worker import run_once


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def _gw(clock, **kw):
    gw = Gateway3(":memory:", clock=clock, lease_s=10.0, backoff_s=2.0, **kw)
    gw.register_worker("w-a", "368", "6789", ["selftest"])
    gw.register_worker("w-rev", "87783", "6788", ["selftest"])
    return gw


def _events(gw, name):
    return [r for r in gw.db.execute("SELECT * FROM audit WHERE event=? ORDER BY seq", (name,))]


# ---------------- F1 ----------------
def test_F1_stale_result_from_old_lease_is_rejected_same_worker_id():
    c = Clock()
    gw = _gw(c)
    tid = gw.submit("selftest", "111", {"seed": 1})["task_id"]
    first = gw.claim("w-a")                                   # tiến trình 1
    assert first["task_id"] == tid and first["fence"] == 1
    c.t += 11                                                 # tiến trình 1 treo, lease hết hạn
    assert gw.claim("w-a") is None                            # claim tự thu hồi lease; việc chờ hết thời gian lùi
    assert gw.task(tid)["status"] == "QUEUED"
    c.t += 2                                                  # qua thời gian lùi (backoff_s=2)
    second = gw.claim("w-a")                                  # tiến trình 2, cùng credential, nhận lại
    assert second["task_id"] == tid and second["fence"] == 2
    with pytest.raises(GatewayError, match="STALE_FENCE"):    # tiến trình 1 tỉnh dậy nộp kết quả CŨ
        gw.complete(tid, "w-a", {"from": "stale-process-1"}, fence=first["fence"])
    t = gw.task(tid)
    assert t["status"] == "LEASED" and t["result"] is None and t["fence"] == 2
    rej = _events(gw, "STALE_RESULT_REJECTED")
    assert len(rej) == 1 and '"fence":1' in rej[0]["data"] and '"current":2' in rej[0]["data"]
    gw.complete(tid, "w-a", {"from": "process-2"}, fence=second["fence"])
    assert gw.task(tid)["result"] == {"from": "process-2"} and gw.task(tid)["status"] == "REVIEW_REQUIRED"
    assert gw.verify_audit()["ok"] is True


def test_F1_stale_failure_cannot_requeue_or_block_the_current_lease():
    c = Clock()
    gw = _gw(c)
    tid = gw.submit("selftest", "111", {"seed": 7}, max_attempts=5)["task_id"]
    first = gw.claim("w-a")
    c.t += 11
    gw.claim("w-a")                                           # tự thu hồi
    c.t += 2
    second = gw.claim("w-a")
    assert second["fence"] == first["fence"] + 1
    with pytest.raises(GatewayError, match="STALE_FENCE"):
        gw.fail(tid, "w-a", "lỗi cũ", retryable=False, fence=first["fence"])
    assert gw.task(tid)["status"] == "LEASED"                  # không bị BLOCKED vì báo lỗi của lần cũ
    assert gw.fail(tid, "w-a", "lỗi thật", fence=second["fence"]) == "QUEUED"


def test_F1_missing_or_forged_fence_is_rejected():
    c = Clock()
    gw = _gw(c)
    tid = gw.submit("selftest", "111", {"seed": 8})["task_id"]
    t = gw.claim("w-a")
    for bad in (None, 0, t["fence"] + 1, True, "1"):
        with pytest.raises(GatewayError, match="STALE_FENCE"):
            gw.complete(tid, "w-a", {"x": 1}, fence=bad)
    assert gw.task(tid)["status"] == "LEASED"
    gw.complete(tid, "w-a", {"x": 1}, fence=t["fence"])
    assert gw.task(tid)["status"] == "REVIEW_REQUIRED"


# ---------------- F2 ----------------
def test_F2_dead_worker_lease_is_recovered_by_next_claim_without_reap():
    c = Clock()
    gw = _gw(c)
    gw.register_worker("w-b", "368", "6789", ["selftest"])
    tid = gw.submit("selftest", "111", {"seed": 2})["task_id"]
    dead = gw.claim("w-a")
    c.t += 60                                                 # tác nhân chết, không ai gọi /gw3/reap
    assert gw.claim("w-b") is None                            # lượt này thu hồi lease, việc vào thời gian lùi
    assert gw.task(tid)["status"] == "QUEUED" and gw.status()["expired_leases"] == 0   # hết kẹt ở LEASED
    c.t += 2                                                  # hết thời gian lùi (backoff_s=2)
    got = gw.claim("w-b")                                     # tác nhân khác rảnh nhận được
    assert got is not None and got["task_id"] == tid and got["fence"] == dead["fence"] + 1
    t = gw.task(tid)
    assert t["status"] == "LEASED" and t["lease_owner"] == "w-b" and t["attempts"] == 1
    exp = _events(gw, "LEASE_EXPIRED")
    assert len(exp) == 1 and '"worker_id":"w-a"' in exp[0]["data"]
    with pytest.raises(GatewayError):                         # tác nhân chết sống lại cũng không nộp được
        gw.complete(tid, "w-a", {"late": True}, fence=dead["fence"])
    gw.complete(tid, "w-b", {"ok": True}, fence=got["fence"])
    assert gw.task(tid)["status"] == "REVIEW_REQUIRED"


def test_F2_claim_reaps_even_when_caller_gets_nothing_and_respects_max_attempts():
    c = Clock()
    gw = _gw(c)
    tid = gw.submit("selftest", "111", {"seed": 3}, max_attempts=1)["task_id"]
    gw.claim("w-a")
    c.t += 60
    assert gw.claim("w-rev") is None                          # hết lượt thử: không giao lại
    t = gw.task(tid)
    assert t["status"] == "BLOCKED" and "LEASE_EXPIRED" in t["last_error"]
    assert gw.status()["expired_leases"] == 0                 # không còn việc kẹt ở LEASED


def test_F2_live_lease_is_not_taken_away():
    c = Clock()
    gw = _gw(c)
    gw.register_worker("w-b", "368", "6789", ["selftest"])
    tid = gw.submit("selftest", "111", {"seed": 4})["task_id"]
    t = gw.claim("w-a")
    c.t += 9                                                  # còn hạn
    assert gw.claim("w-b") is None
    gw.complete(tid, "w-a", {"ok": True}, fence=t["fence"])
    assert gw.task(tid)["status"] == "REVIEW_REQUIRED" and not _events(gw, "LEASE_EXPIRED")


# ---------------- tương thích và đường vận hành ----------------
def test_worker_run_once_uses_fence_end_to_end():
    c = Clock()
    gw = _gw(c)
    tid = gw.submit("selftest", "111", {"seed": 5})["task_id"]
    out = run_once(gw, "w-a")
    assert out["task_id"] == tid and out["status"] == "REVIEW_REQUIRED"
    assert gw.review(tid, "w-rev", "PASS") == "REVIEWED_PASS"
    assert gw.verify_audit()["ok"] is True


def test_old_store_without_fence_column_is_migrated_additively(tmp_path):
    p = tmp_path / "old.db"
    gw = Gateway3(p, clock=Clock())
    gw.register_worker("w-a", "368", "6789", ["selftest"])
    tid = gw.submit("selftest", "111", {"seed": 6})["task_id"]
    head = gw.verify_audit()["head"]
    gw.db.close()
    db = sqlite3.connect(p)                                   # dựng lại kho kiểu cũ: bỏ cột fence
    db.executescript("ALTER TABLE tasks DROP COLUMN fence;")
    db.close()
    gw2 = Gateway3(p, clock=Clock())
    assert "fence" in {r[1] for r in gw2.db.execute("PRAGMA table_info(tasks)")}
    assert gw2.task(tid)["fence"] == 0 and gw2.verify_audit()["head"] == head   # không mất dữ liệu, chuỗi giữ nguyên
    t = gw2.claim("w-a")
    assert t["fence"] == 1
    gw2.complete(tid, "w-a", {"ok": True}, fence=1)


def test_http_result_requires_current_fence(tmp_path):
    from tests.test_p3_agent_auth import bearer, mk, tok
    _, c = mk(tmp_path)
    HG = {"X-HG-Token": "hg-s3cret"}
    sub = bearer(tok(c, "Lead SLT", "368", "6789").json())
    mk368 = c.post("/sbt/368/missions", json={"title": "Thử fencing"}, headers=sub).json()["mission_key"]
    w = tok(c, "6789-SBT-0", "368", "6789").json()
    g = {"credential_id": w["credential_id"], "scope": "execute_approved", "hg_ref": "HG-505-20261217",
         "role": "executor", "mission_key": mk368}
    assert c.post("/auth/hg-grants", json=g, headers=HG).status_code == 200
    body = {"worker_id": "6789-SBT-0", "sbt_id": "368", "branch": "6789", "capabilities": ["selftest"]}
    assert c.post("/gw3/workers", json=body, headers=bearer(w)).status_code == 200
    t = c.post("/gw3/tasks", json={"kind": "selftest", "owner_sbt": "368", "seed": 3, "mission_key": mk368},
               headers=sub).json()
    lease = c.post("/gw3/workers/6789-SBT-0/claim", headers=bearer(w)).json()
    assert lease["task_id"] == t["task_id"] and lease["fence"] == 1
    url = f"/gw3/tasks/{t['task_id']}/result"
    assert c.post(url, json={"worker_id": "6789-SBT-0", "result": {"v": 1}}, headers=bearer(w)).status_code == 422
    r = c.post(url, json={"worker_id": "6789-SBT-0", "result": {"v": 1}, "fence": 2}, headers=bearer(w))
    assert r.status_code == 409 and "STALE_FENCE" in r.text
    assert c.get(f"/gw3/tasks/{t['task_id']}", headers=OP_H).json()["status"] == "LEASED"
    ok = c.post(url, json={"worker_id": "6789-SBT-0", "result": {"v": 1}, "fence": 1}, headers=bearer(w))
    assert ok.status_code == 200 and ok.json()["status"] == "REVIEW_REQUIRED"


OP_H = {"Authorization": "Bearer op-t0k"}
