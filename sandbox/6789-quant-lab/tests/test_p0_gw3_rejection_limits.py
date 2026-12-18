"""P0 • Gateway 3.0 • hai ghi chú mức thấp của 87783 (18/12/2026) trên 2647be8.

1. fence = 0, âm, chữ, số thực hoặc true bị 422 nhưng không để lại dòng kiểm toán (Pydantic chặn trước handler).
   Sau khi sửa: 422 như cũ và có RESULT_REJECTED lý do INVALID_FENCE; giá trị lạ không được chép vào nhật ký.
2. Chưa giới hạn tần suất dòng "nộp bị từ chối" cho cùng một việc. Sau khi sửa: tối đa REJECT_MAX dòng mỗi cửa sổ,
   thêm đúng một dòng REJECTIONS_THROTTLED, lần nộp vẫn bị từ chối, sang cửa sổ mới lại ghi bình thường.
"""
import json
import sqlite3

import pytest

from cfpq.gw3.core import Gateway3, GatewayError
from tests.test_p0_gw3_rejection_audit import Clock, _gw


def _events(db, task_id):
    return [(r[0], json.loads(r[1])) for r in db.execute(
        "SELECT event, data FROM audit WHERE task_id=? AND event IN "
        "('RESULT_REJECTED','STALE_RESULT_REJECTED','REJECTIONS_THROTTLED') ORDER BY seq", (task_id,))]


def test_rejection_rows_are_limited_per_task_and_window():
    c = Clock()
    gw = _gw(c)
    tid = gw.submit("selftest", "111", {"seed": 11})["task_id"]
    assert gw.claim("w-a")["task_id"] == tid
    other = gw.submit("selftest", "111", {"seed": 12})["task_id"]
    for i in range(Gateway3.REJECT_MAX + 15):                  # tràn ngập: lẫn tác nhân khác và fence cũ
        with pytest.raises(GatewayError):
            if i % 2:
                gw.complete(tid, "w-b", {"x": i}, fence=1)
            else:
                gw.complete(tid, "w-a", {"x": i}, fence=99)
    ev = _events(gw.db, tid)
    assert len(ev) == Gateway3.REJECT_MAX + 1
    assert ev[-1] == ("REJECTIONS_THROTTLED", {"window_s": Gateway3.REJECT_WINDOW_S, "max": Gateway3.REJECT_MAX})
    assert gw.task(tid)["status"] == "LEASED" and gw.task(tid)["result"] is None
    assert gw.record_rejected_result(other, "w-b", "X") is True   # việc khác không bị ảnh hưởng
    c.t += Gateway3.REJECT_WINDOW_S + 1                            # cửa sổ mới (lease cũng đã hết hạn)
    with pytest.raises(GatewayError, match="LEASE_EXPIRED"):
        gw.complete(tid, "w-a", {}, fence=1)
    assert _events(gw.db, tid)[-1][1]["reason"] == "LEASE_EXPIRED"
    assert gw.verify_audit()["ok"] is True


@pytest.mark.parametrize("bad", [0, -3, "1", "abc", 1.5, True, [1], {"f": 1}])
def test_invalid_fence_over_http_is_422_and_audited(tmp_path, bad):
    from tests.test_p0_gw3_fencing import OP_H
    from tests.test_p3_agent_auth import bearer, mk, tok
    _, c = mk(tmp_path)
    sub = bearer(tok(c, "Lead SLT", "368", "6789").json())
    mk368 = c.post("/sbt/368/missions", json={"title": "Thử fence sai"}, headers=sub).json()["mission_key"]
    w = tok(c, "6789-SBT-0", "368", "6789").json()
    g = {"credential_id": w["credential_id"], "scope": "execute_approved", "hg_ref": "HG-505-20261218",
         "role": "executor", "mission_key": mk368}
    assert c.post("/auth/hg-grants", json=g, headers={"X-HG-Token": "hg-s3cret"}).status_code == 200
    body = {"worker_id": "6789-SBT-0", "sbt_id": "368", "branch": "6789", "capabilities": ["selftest"]}
    assert c.post("/gw3/workers", json=body, headers=bearer(w)).status_code == 200
    t = c.post("/gw3/tasks", json={"kind": "selftest", "owner_sbt": "368", "seed": 5, "mission_key": mk368},
               headers=sub).json()
    assert c.post("/gw3/workers/6789-SBT-0/claim", headers=bearer(w)).json()["fence"] == 1
    url = f"/gw3/tasks/{t['task_id']}/result"
    r = c.post(url, json={"worker_id": "6789-SBT-0", "result": {"v": 1}, "fence": bad}, headers=bearer(w))
    assert r.status_code == 422
    db = sqlite3.connect(tmp_path / "gw3.db")
    assert _events(db, t["task_id"]) == [("RESULT_REJECTED",
                                          {"worker_id": "6789-SBT-0", "reason": "INVALID_FENCE", "fence": None})]
    assert c.get(f"/gw3/tasks/{t['task_id']}", headers=OP_H).json()["status"] == "LEASED"
    ok = c.post(url, json={"worker_id": "6789-SBT-0", "result": {"v": 1}, "fence": 1}, headers=bearer(w))
    assert ok.status_code == 200
