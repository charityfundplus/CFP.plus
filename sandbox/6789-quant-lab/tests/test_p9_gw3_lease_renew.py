"""P9 • Gateway 3.0 • gia hạn lease (heartbeat) và chống thực thi trùng, cho Temporal V2 gọi vào (HG 20/12/2026).

Quyết định Human Governance 20/12/2026: Temporal V2 (gói 6873 Muse) gọi vào hàng việc Gateway 3.0 sẵn có, không dựng
kho lease thứ hai. 6776 (DANH-GIA-6776.md) chỉ ra: lease không gia hạn thì bước chạy dài vượt TTL, tác nhân khác giành
việc và cả hai cùng làm. Ở Gateway: renew() gia hạn theo heartbeat, chỉ chủ lease còn hạn và đúng fence; kết quả của
lần giao cũ vẫn bị từ chối; việc đã xong (REVIEW_REQUIRED, REVIEWED_PASS) không được xếp lại để thực thi lần nữa.
Chạy cả SQLite và PostgreSQL (tests/test_p6_gw3_pg.py nhập lại tệp này).
"""
import json

import pytest

from cfpq.gw3.core import Gateway3, GatewayError


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def _gw(c, lease_s=10.0):
    gw = Gateway3(":memory:", clock=c, lease_s=lease_s, backoff_s=2.0)
    gw.register_worker("local", "368", "6789", ["selftest"])
    gw.register_worker("cloud", "368", "6789", ["selftest"])
    gw.register_worker("rv", "3680", "6788", ["selftest"])
    return gw


def _events(gw, tid, ev):
    return [json.loads(r[0]) for r in gw.db.execute("SELECT data FROM audit WHERE task_id=? AND event=? ORDER BY seq",
                                                    (tid, ev))]


def test_heartbeat_keeps_lease_past_ttl_and_blocks_second_executor():
    c = Clock()
    gw = _gw(c)
    tid = gw.submit("selftest", "368", {"seed": 1})["task_id"]
    t = gw.claim("local")
    for _ in range(5):                                   # bước dài 40 giây, TTL 10 giây, heartbeat mỗi 8 giây
        c.t += 8
        r = gw.renew(tid, "local", fence=t["fence"])
        assert r["lease_until"] == c.t + 10
        assert gw.claim("cloud") is None                 # không ai giành được việc đang giữ
        assert gw.reap_expired() == 0
    gw.complete(tid, "local", {"ok": True}, fence=t["fence"])
    assert gw.task(tid)["status"] == "REVIEW_REQUIRED"
    assert len(_events(gw, tid, "LEASE_RENEWED")) == 5 and len(_events(gw, tid, "TASK_LEASED")) == 1
    assert gw.verify_audit()["ok"] is True


def test_renew_does_not_stack():
    c = Clock()
    gw = _gw(c)
    tid = gw.submit("selftest", "368", {"seed": 2})["task_id"]
    t = gw.claim("local")
    for _ in range(3):
        gw.renew(tid, "local", fence=t["fence"])
    assert gw.task(tid)["lease_until"] == c.t + 10


def test_no_heartbeat_expires_then_old_holder_can_neither_renew_nor_complete():
    """Kịch bản của 6776 (kiem-lease-het-han-6776.py): quá TTL không heartbeat thì tác nhân khác giành được;
    bên cũ không gia hạn, không nộp được kết quả; chỉ một kết quả được nhận."""
    c = Clock()
    gw = _gw(c)
    tid = gw.submit("selftest", "368", {"seed": 3})["task_id"]
    t1 = gw.claim("local")
    c.t += 11
    with pytest.raises(GatewayError, match="LEASE_EXPIRED"):
        gw.renew(tid, "local", fence=t1["fence"])
    assert gw.reap_expired() == 1                         # thu hồi, xếp lại sau backoff
    c.t += 3
    t2 = gw.claim("cloud")
    assert t2 and t2["task_id"] == tid and t2["fence"] == t1["fence"] + 1
    for call in ("renew", "complete"):
        args = () if call == "renew" else ({"from": "local"},)
        with pytest.raises(GatewayError, match="NOT_LEASE_OWNER"):
            getattr(gw, call)(tid, "local", *args, fence=t1["fence"])
    gw.renew(tid, "cloud", fence=t2["fence"])
    gw.complete(tid, "cloud", {"from": "cloud"}, fence=t2["fence"])
    assert gw.task(tid)["result"] == {"from": "cloud"} and len(_events(gw, tid, "TASK_RESULT")) == 1


def test_renew_rejections_are_audited_and_change_nothing():
    c = Clock()
    gw = _gw(c)
    tid = gw.submit("selftest", "368", {"seed": 4})["task_id"]
    t = gw.claim("local")
    before = gw.task(tid)["lease_until"]
    with pytest.raises(GatewayError, match="STALE_FENCE"):
        gw.renew(tid, "local", fence=t["fence"] + 1)
    with pytest.raises(GatewayError, match="NOT_LEASE_OWNER"):
        gw.renew(tid, "cloud", fence=t["fence"])
    assert gw.task(tid)["lease_until"] == before and not _events(gw, tid, "LEASE_RENEWED")
    assert {r for r in (x[0] for x in gw.db.execute("SELECT event FROM audit WHERE task_id=?", (tid,)))} >= {
        "STALE_RESULT_REJECTED", "RESULT_REJECTED"}
    with pytest.raises(GatewayError, match="Không có việc"):
        gw.renew("T-khong-co", "local", fence=1)


def test_finished_task_is_never_reset_or_renewed():
    c = Clock()
    gw = _gw(c)
    tid = gw.submit("selftest", "368", {"seed": 5})["task_id"]
    t = gw.claim("local")
    gw.complete(tid, "local", {"ok": 1}, fence=t["fence"])
    for call, args in (("renew", ()), ("fail", ("boom",)), ("complete", ({"ok": 2},))):
        with pytest.raises(GatewayError, match="NOT_LEASED"):
            getattr(gw, call)(tid, "local", *args, fence=t["fence"])
    c.t += 10_000
    assert gw.reap_expired() == 0 and gw.claim("cloud") is None
    assert gw.task(tid)["status"] == "REVIEW_REQUIRED" and gw.task(tid)["result"] == {"ok": 1}


@pytest.mark.parametrize("verdict", [None, "PASS"])
def test_same_content_after_done_is_refused_even_with_new_idem_key(verdict):
    c = Clock()
    gw = _gw(c)
    tid = gw.submit("selftest", "368", {"seed": 6}, idem_key="a")["task_id"]
    t = gw.claim("local")
    gw.complete(tid, "local", {"ok": 1}, fence=t["fence"])
    if verdict:
        gw.review(tid, "rv", verdict)
    assert gw.submit("selftest", "368", {"seed": 6}, idem_key="a")["task_id"] == tid      # cùng idem_key: việc cũ
    with pytest.raises(GatewayError, match="ALREADY_DONE"):
        gw.submit("selftest", "368", {"seed": 6}, idem_key="b")
    out = gw.submit_many([{"kind": "selftest", "owner_sbt": "368", "payload": {"seed": 6}, "idem_key": "c"},
                          {"kind": "selftest", "owner_sbt": "368", "payload": {"seed": 7}, "idem_key": "d"}])
    assert out[0]["status"] == "REJECTED" and out[0]["error"].startswith("ALREADY_DONE")
    assert out[1]["status"] == "QUEUED"
    assert gw.db.execute("SELECT COUNT(*) FROM tasks WHERE content_key=?", (gw.task(tid)["content_key"],)
                         ).fetchone()[0] == 1


def test_failed_or_blocked_work_can_be_redone():
    c = Clock()
    gw = _gw(c)
    tid = gw.submit("selftest", "368", {"seed": 8}, idem_key="a")["task_id"]
    t = gw.claim("local")
    gw.complete(tid, "local", {"ok": 0}, fence=t["fence"])
    gw.review(tid, "rv", "FAIL")
    assert gw.submit("selftest", "368", {"seed": 8}, idem_key="b")["status"] == "QUEUED"
    gw2 = _gw(Clock())
    t2 = gw2.submit("selftest", "368", {"seed": 9}, idem_key="x", max_attempts=1)["task_id"]
    tt = gw2.claim("local")
    gw2.fail(t2, "local", "boom", retryable=False, fence=tt["fence"])
    assert gw2.task(t2)["status"] == "BLOCKED"
    assert gw2.submit("selftest", "368", {"seed": 9}, idem_key="y")["status"] == "QUEUED"


def test_http_renew_requires_executor_token_and_valid_fence(tmp_path):
    from tests.test_p0_gw3_fencing import OP_H
    from tests.test_p3_agent_auth import bearer, hg_mission, mk, tok
    _, c = mk(tmp_path)
    HG = {"X-HG-Token": "hg-s3cret"}
    sub = bearer(tok(c, "Lead SLT", "368", "6789").json())
    m = hg_mission(c, sub, "368", "Thử gia hạn lease").json()["mission_key"]
    w = tok(c, "6789-SBT-0", "368", "6789").json()
    other = tok(c, "6789-SBT-1", "368", "6789").json()
    g = {"credential_id": w["credential_id"], "scope": "execute_approved", "hg_ref": "HG-THU-P9", "role": "executor",
         "mission_key": m}
    assert c.post("/auth/hg-grants", json=g, headers=HG).status_code == 200
    body = {"worker_id": "6789-SBT-0", "sbt_id": "368", "branch": "6789", "capabilities": ["selftest"]}
    assert c.post("/gw3/workers", json=body, headers=bearer(w)).status_code == 200
    t = c.post("/gw3/tasks", json={"kind": "selftest", "owner_sbt": "368", "seed": 9, "mission_key": m},
               headers=sub).json()
    lease = c.post("/gw3/workers/6789-SBT-0/claim", headers=bearer(w)).json()
    tid, fence = t["task_id"], lease["fence"]
    ok = c.post(f"/gw3/tasks/{tid}/renew", json={"worker_id": "6789-SBT-0", "fence": fence}, headers=bearer(w))
    assert ok.status_code == 200 and ok.json()["fence"] == fence
    assert c.post(f"/gw3/tasks/{tid}/renew", json={"worker_id": "6789-SBT-0", "fence": fence},
                  headers=bearer(other)).status_code == 403                           # token không phải của worker
    for bad in (None, 0, "1", True):
        assert c.post(f"/gw3/tasks/{tid}/renew", json={"worker_id": "6789-SBT-0", "fence": bad},
                      headers=bearer(w)).status_code == 422
    assert c.post(f"/gw3/tasks/{tid}/renew", json={"worker_id": "6789-SBT-0", "fence": fence + 1},
                  headers=bearer(w)).status_code == 409                               # fence cũ hoặc sai
    assert c.post(f"/gw3/tasks/{tid}/renew", json={"worker_id": "6789-SBT-0", "fence": fence},
                  headers=OP_H).status_code in (401, 403)                             # operator không gia hạn thay
