"""P0 • Gateway 3.0 • nhận xét mức thấp của 87783 (18/12/2026) trên fb64266.

Kết quả bị từ chối vì thiếu fence hoặc do tác nhân khác gửi thì không để lại dòng nào trong nhật ký kiểm toán.
Sau khi sửa: mọi lần nộp bị từ chối với một việc có thật đều ghi RESULT_REJECTED (hoặc STALE_RESULT_REJECTED khi
sai fence) kèm lý do, không đổi trạng thái việc, và chuỗi băm vẫn hợp lệ. ID việc bịa không ghi để nhật ký không phình.
"""
import json
import sqlite3

import pytest

from cfpq.gw3.core import Gateway3, GatewayError


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def _gw(c):
    gw = Gateway3(":memory:", clock=c, lease_s=10.0, backoff_s=2.0)
    gw.register_worker("w-a", "368", "6789", ["selftest"])
    gw.register_worker("w-b", "3680", "6788", ["selftest"])
    return gw


def _rej(db):
    return [(r[0], json.loads(r[1])) for r in db.execute(
        "SELECT event, data FROM audit WHERE event IN ('RESULT_REJECTED','STALE_RESULT_REJECTED') ORDER BY seq")]


@pytest.mark.parametrize("call", ["complete", "fail"])
def test_other_worker_submission_is_rejected_and_audited(call):
    c = Clock()
    gw = _gw(c)
    tid = gw.submit("selftest", "111", {"seed": 1})["task_id"]
    t = gw.claim("w-a")
    args = ({"x": 1},) if call == "complete" else ("boom",)
    for fence in (t["fence"], None):                         # tác nhân khác, có hoặc thiếu fence
        with pytest.raises(GatewayError, match="NOT_LEASE_OWNER"):
            getattr(gw, call)(tid, "w-b", *args, fence=fence)
    assert _rej(gw.db) == [("RESULT_REJECTED", {"worker_id": "w-b", "reason": "NOT_LEASE_OWNER", "fence": 1}),
                           ("RESULT_REJECTED", {"worker_id": "w-b", "reason": "NOT_LEASE_OWNER", "fence": None})]
    s = gw.task(tid)
    assert s["status"] == "LEASED" and s["lease_owner"] == "w-a" and s["attempts"] == 0 and s["result"] is None
    assert gw.verify_audit()["ok"] is True


def test_missing_fence_on_own_lease_is_audited():
    c = Clock()
    gw = _gw(c)
    tid = gw.submit("selftest", "111", {"seed": 2})["task_id"]
    gw.claim("w-a")
    with pytest.raises(GatewayError, match="STALE_FENCE"):
        gw.complete(tid, "w-a", {"x": 1}, fence=None)
    assert _rej(gw.db) == [("STALE_RESULT_REJECTED", {"worker_id": "w-a", "fence": None, "current": 1})]


def test_expired_and_not_leased_submissions_are_audited():
    c = Clock()
    gw = _gw(c)
    tid = gw.submit("selftest", "111", {"seed": 3})["task_id"]
    with pytest.raises(GatewayError, match="NOT_LEASED"):    # chưa ai nhận
        gw.complete(tid, "w-a", {"x": 1}, fence=1)
    t = gw.claim("w-a")
    c.t += 11                                                # lease hết hạn, chưa bị thu hồi
    with pytest.raises(GatewayError, match="LEASE_EXPIRED"):
        gw.fail(tid, "w-a", "late", fence=t["fence"])
    assert [d["reason"] for _, d in _rej(gw.db)] == ["NOT_LEASED", "LEASE_EXPIRED"]
    assert gw.task(tid)["attempts"] == 0 and gw.verify_audit()["ok"] is True


def test_unknown_task_is_not_written_to_audit():
    gw = _gw(Clock())
    n = gw.db.execute("SELECT COUNT(*) FROM audit").fetchone()[0]
    with pytest.raises(GatewayError, match="Không có việc"):
        gw.complete("khong-co", "w-a", {}, fence=1)
    assert gw.record_rejected_result("khong-co", "w-a", "X") is False
    assert gw.db.execute("SELECT COUNT(*) FROM audit").fetchone()[0] == n


def test_http_rejections_leave_audit_rows(tmp_path):
    from tests.test_p0_gw3_fencing import OP_H
    from tests.test_p3_agent_auth import bearer, mk, tok
    _, c = mk(tmp_path)
    HG = {"X-HG-Token": "hg-s3cret"}
    sub = bearer(tok(c, "Lead SLT", "368", "6789").json())
    mk368 = c.post("/sbt/368/missions", json={"title": "Thử kiểm toán"}, headers=sub).json()["mission_key"]
    w = tok(c, "6789-SBT-0", "368", "6789").json()
    other = tok(c, "6789-SBT-1", "368", "6789").json()        # cùng SBT nhưng không có vai trò executor
    g = {"credential_id": w["credential_id"], "scope": "execute_approved", "hg_ref": "HG-505-20261218",
         "role": "executor", "mission_key": mk368}
    assert c.post("/auth/hg-grants", json=g, headers=HG).status_code == 200
    g2 = {**g, "credential_id": other["credential_id"], "mission_key": c.post(
        "/sbt/368/missions", json={"title": "Nhiệm vụ khác"}, headers=sub).json()["mission_key"]}
    assert c.post("/auth/hg-grants", json=g2, headers=HG).status_code == 200
    body = {"worker_id": "6789-SBT-0", "sbt_id": "368", "branch": "6789", "capabilities": ["selftest"]}
    assert c.post("/gw3/workers", json=body, headers=bearer(w)).status_code == 200
    t = c.post("/gw3/tasks", json={"kind": "selftest", "owner_sbt": "368", "seed": 4, "mission_key": mk368},
               headers=sub).json()
    assert c.post("/gw3/workers/6789-SBT-0/claim", headers=bearer(w)).json()["fence"] == 1
    url = f"/gw3/tasks/{t['task_id']}/result"
    assert c.post(url, json={"worker_id": "6789-SBT-0", "result": {"v": 1}}, headers=bearer(w)).status_code == 422
    assert c.post(url, json={"worker_id": "6789-SBT-0", "result": {}, "fence": 1},
                  headers=bearer(other)).status_code == 403              # token của tác nhân khác
    assert c.post(url, json={"worker_id": "6789-SBT-1", "result": {}, "fence": 1},
                  headers=bearer(other)).status_code == 403              # không có vai trò executor trên việc này
    db = sqlite3.connect(tmp_path / "gw3.db")
    assert [d["reason"] for _, d in _rej(db)] == ["MISSING_FENCE", "TOKEN_NOT_FOR_WORKER", "NOT_TASK_EXECUTOR"]
    assert c.get(f"/gw3/tasks/{t['task_id']}", headers=OP_H).json()["status"] == "LEASED"
    ok = c.post(url, json={"worker_id": "6789-SBT-0", "result": {"v": 1}, "fence": 1}, headers=bearer(w))
    assert ok.status_code == 200
