"""P12 • Gateway 3.0 • giao việc chủ động theo giây, kiểm tra trước khi giao, Team dự phòng (HG 21/12/2026 00:38Z).

Mục 1–5 và 10 của chỉ đạo: kiểm tra kết nối, quyền, năng lực, tài nguyên trước khi giao; không giao cho Team mất
liên lạc, tự chọn Team dự phòng đủ điều kiện; điều phối theo sự kiện/giây; vòng đủ giao → nhận → thực thi → kiểm
chứng → phản hồi; dùng chung cho 5 Nhóm • 10 Chương (thứ tự dự phòng theo Chương rồi Nhóm). Không tự ACK.
"""
import json

import pytest

from cfpq.gw3.core import Gateway3, GatewayError
from cfpq.gw3.dispatch import Dispatcher


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def _ev(gw, tid, ev):
    return [json.loads(r[0]) for r in gw.db.execute("SELECT data FROM audit WHERE task_id=? AND event=? ORDER BY seq",
                                                    (tid, ev))]


def _setup(c, **kw):
    gw = Gateway3(":memory:", clock=c, lease_s=60.0, backoff_s=2.0)
    d = Dispatcher(gw, hb_ttl_s=15.0, accept_s=5.0, **kw)
    return gw, d


def test_no_dispatch_to_unreachable_team_backup_same_chapter_then_group():
    c = Clock()
    gw, d = _setup(c)
    gw.register_worker("w368", "368", "6789", ["selftest"])      # Team chủ nhà của việc
    gw.register_worker("w3680", "3680", "6789", ["selftest"])    # cùng Chương 3
    gw.register_worker("w135", "135", "6789", ["selftest"])      # cùng Nhóm 135 (Chương 1)
    gw.register_worker("w9", "9", "6789", ["selftest"])          # khác Nhóm
    c.t += 20                                                    # mọi nhịp tim đăng ký đã quá 15 giây
    for w in ("w3680", "w135", "w9"):
        d.heartbeat(w)
    r = d.submit("selftest", "368", {"seed": 1})
    t = gw.task(r["task_id"])
    assert t["status"] == "LEASED" and t["executor"] == "w3680"   # chủ nhà mất liên lạc → dự phòng cùng Chương
    assert _ev(gw, r["task_id"], "TASK_LEASED")[0]["tier"] == "du_phong_chuong"
    # dự phòng cùng Chương không xác nhận kịp → thu hồi (không tính lượt thử) → dự phòng cùng Nhóm
    c.t += 6
    d.tick()
    t = gw.task(r["task_id"])
    assert t["executor"] == "w135" and t["attempts"] == 0
    assert _ev(gw, r["task_id"], "TASK_RELEASED")[0]["reason"] == "ACCEPT_TIMEOUT"
    assert _ev(gw, r["task_id"], "TASK_LEASED")[-1]["tier"] == "du_phong_nhom"
    # chủ nhà có nhịp tim trở lại: việc mới đi thẳng tới chủ nhà
    d.heartbeat("w368")
    r2 = d.submit("selftest", "368", {"seed": 2})
    assert gw.task(r2["task_id"])["executor"] == "w368"


def test_precheck_permission_capability_resources():
    c = Clock()
    gw, d = _setup(c)
    gw.register_worker("a", "368", "6789", ["selftest"])
    gw.register_worker("b", "3680", "6788", ["selftest", "kelly"], max_leases=1)
    d.heartbeat("a", {"ram_mb": 256}, missions={"M-1"})
    d.heartbeat("b", {"ram_mb": 4096})
    # năng lực: chỉ b có kelly
    t1 = d.submit("kelly", "368", {"seed": 1, "params": {}})
    assert gw.task(t1["task_id"])["executor"] == "b"
    # tài nguyên: b hết chỗ lease, a thiếu RAM → không ai đủ điều kiện, ghi NO_ELIGIBLE_TEAM một lần, việc chờ
    # (việc gắn M-1 để a có quyền: lý do duy nhất không giao là tài nguyên; sửa theo 87783 lô 7 — tác nhân bị giới
    #  hạn nhiệm vụ không nhận việc không gắn nhiệm vụ, xem test_mission_restricted_agent_never_gets_task_without_…)
    t2 = d.submit("selftest", "368", {"seed": 2, "tai_nguyen": {"ram_mb": 1024}, "mission_key": "M-1"})
    assert gw.task(t2["task_id"])["status"] == "QUEUED"
    d.tick()
    assert len(_ev(gw, t2["task_id"], "NO_ELIGIBLE_TEAM")) == 1
    # quyền: việc nhánh 6788 không giao cho a (nhánh 6789); nhiệm vụ M-2 a không có quyền
    t3 = d.submit("selftest", "368", {"seed": 3}, branch="6788")
    t4 = d.submit("selftest", "368", {"seed": 4, "mission_key": "M-2"})
    t5 = d.submit("selftest", "368", {"seed": 5, "mission_key": "M-1"})
    assert gw.task(t3["task_id"])["status"] == "QUEUED"
    assert gw.task(t4["task_id"])["status"] == "QUEUED"
    assert gw.task(t5["task_id"])["executor"] == "a"
    w = {x["worker_id"]: x for x in gw.workers()}
    rd = d.readiness(w["a"], gw.task(t2["task_id"]))
    assert rd == {"ok": False, "ket_noi": True, "quyen": True, "nang_luc": True, "tai_nguyen": False}


def test_full_loop_accept_execute_review_feedback_and_decline_goes_to_backup():
    c = Clock()
    gw, d = _setup(c)
    gw.register_worker("x", "368", "6789", ["selftest"])
    gw.register_worker("y", "3680", "6789", ["selftest"])
    gw.register_worker("rv", "6776", "6776", ["selftest"])
    for w in ("x", "y", "rv"):
        d.heartbeat(w)
    r = d.submit("selftest", "368", {"seed": 7})
    box = d.inbox("x")
    assert [v["task_id"] for v in box["viec"]] == [r["task_id"]] and box["viec"][0]["can_xac_nhan"]
    f = box["viec"][0]["fence"]
    # x từ chối → giao ngay y (dự phòng), không tính lượt thử
    out = d.decline(r["task_id"], "x", f, "đang bận")
    assert out["status"] == "LEASED" and out["executor"] == "y"
    f2 = d.inbox("y")["viec"][0]["fence"]
    assert f2 == f + 1
    with pytest.raises(GatewayError):                 # kết quả muộn của lần giao cũ bị từ chối
        gw.complete(r["task_id"], "x", {"v": 1}, fence=f)
    d.accept(r["task_id"], "y", f2)
    c.t += 30                                         # quá accept_s nhưng đã xác nhận: không bị thu hồi
    d.tick()
    assert gw.task(r["task_id"])["executor"] == "y"
    gw.complete(r["task_id"], "y", {"v": 1}, fence=f2)
    assert gw.review(r["task_id"], "rv", "PASS", "đạt") == "REVIEWED_PASS"
    fb = d.inbox("y")["phan_hoi"]
    assert fb[0]["task_id"] == r["task_id"] and fb[0]["verdict"] == "PASS" and fb[0]["status"] == "REVIEWED_PASS"
    st = d.report()
    assert st["giao"] == 2 and st["tra_lai"] == 1 and st["xac_nhan"] == 1 and st["self_ack_possible"] is False


def test_dispatch_latency_is_seconds_not_hours_and_chapters_shared():
    """1.110 việc cho 10 Chương × 111 ID giả lập (Sandbox, :memory:): giao ngay khi nhận, đo độ trễ thật."""
    gw = Gateway3(":memory:", lease_s=60.0)
    d = Dispatcher(gw, hb_ttl_s=15.0, accept_s=5.0)
    for ch in range(10):
        gw.register_worker(f"w{ch}", str(ch), "6789", ["selftest"], max_leases=16)
        d.heartbeat(f"w{ch}")
    import time
    t0 = time.perf_counter()
    done = 0
    for i in range(1110):
        ch = i % 10
        r = d.submit("selftest", str(ch), {"seed": i})
        t = gw.task(r["task_id"])
        if t["status"] == "LEASED":
            assert t["executor_sbt"] == str(ch)        # mỗi Chương nhận việc của Chương mình
            gw.accept(r["task_id"], t["executor"], t["fence"])
            gw.complete(r["task_id"], t["executor"], {"v": i}, fence=t["fence"])
            done += 1
    secs = time.perf_counter() - t0
    assert done == 1110 and secs < 60
    rep = d.report()
    assert rep["do_tre_giao_ms"]["p95"] is not None and rep["do_tre_giao_ms"]["p95"] < 1000


def test_background_loop_expires_in_seconds():
    c = Clock()
    gw, d = _setup(c)
    gw.register_worker("p", "368", "6789", ["selftest"])
    gw.register_worker("q", "368", "6789", ["selftest"])
    d.heartbeat("p")
    d.heartbeat("q")
    r = d.submit("selftest", "368", {"seed": 1})
    first = gw.task(r["task_id"])["executor"]
    c.t += 6
    d.chay_nen(0.05)
    import time
    for _ in range(100):
        if gw.task(r["task_id"])["executor"] != first:
            break
        time.sleep(0.02)
    d.dung()
    assert gw.task(r["task_id"])["executor"] != first
    assert gw.verify_audit()["ok"]


def test_accept_s_must_fit_lease():
    gw = Gateway3(":memory:", lease_s=10.0)
    with pytest.raises(GatewayError):
        Dispatcher(gw, accept_s=20.0)
    with pytest.raises(GatewayError):
        Dispatcher(gw).heartbeat("chua-dang-ky")


def test_http_heartbeat_push_accept_and_mission_permission(tmp_path, monkeypatch):
    """Qua API thật với token riêng từng tác nhân: nhịp tim → được giao ngay → accept; quyền nhiệm vụ lấy từ token;
    token của tác nhân khác không dùng được; không cấp quyền mới."""
    monkeypatch.setenv("CFPQ_DIEU_PHOI_CHU_KY_S", "0")
    from tests.test_p3_agent_auth import bearer, hg_mission, mk, tok
    _, c = mk(tmp_path)
    HG = {"X-HG-Token": "hg-s3cret"}
    sub = bearer(tok(c, "Lead SLT", "368", "6789").json())
    mk368 = hg_mission(c, sub, "368", "Thử giao chủ động").json()["mission_key"]
    w = tok(c, "6789-SBT-0", "368", "6789").json()
    g = {"credential_id": w["credential_id"], "scope": "execute_approved", "hg_ref": "HG-505-20261221",
         "role": "executor", "mission_key": mk368}
    assert c.post("/auth/hg-grants", json=g, headers=HG).status_code == 200
    body = {"worker_id": "6789-SBT-0", "sbt_id": "368", "branch": "6789", "capabilities": ["selftest"]}
    assert c.post("/gw3/workers", json=body, headers=bearer(w)).status_code == 200
    hb = c.post("/gw3/workers/6789-SBT-0/heartbeat", json={"tai_nguyen": {"ram_mb": 2048}}, headers=bearer(w))
    assert hb.status_code == 200 and hb.json()["viec"] == []
    t = c.post("/gw3/tasks", json={"kind": "selftest", "owner_sbt": "368", "seed": 3, "mission_key": mk368,
                                   "tai_nguyen": {"ram_mb": 1024}}, headers=sub).json()
    box = c.post("/gw3/workers/6789-SBT-0/heartbeat", json={}, headers=bearer(w)).json()
    assert [v["task_id"] for v in box["viec"]] == [t["task_id"]] and box["viec"][0]["can_xac_nhan"]
    f = box["viec"][0]["fence"]
    other = tok(c, "6789-SBT-1", "368", "6789").json()
    assert c.post(f"/gw3/tasks/{t['task_id']}/accept", json={"worker_id": "6789-SBT-0", "fence": f},
                  headers=bearer(other)).status_code == 403
    ok = c.post(f"/gw3/tasks/{t['task_id']}/accept", json={"worker_id": "6789-SBT-0", "fence": f}, headers=bearer(w))
    assert ok.status_code == 200
    # việc thuộc nhiệm vụ khác: tác nhân không có quyền executor → không được giao, nằm chờ
    mk2 = hg_mission(c, sub, "368", "Nhiệm vụ chưa cấp").json()["mission_key"]
    t2 = c.post("/gw3/tasks", json={"kind": "selftest", "owner_sbt": "368", "seed": 4, "mission_key": mk2},
                headers=sub).json()
    c.post("/gw3/workers/6789-SBT-0/heartbeat", json={}, headers=bearer(w))
    st = c.get(f"/gw3/tasks/{t2['task_id']}", headers=OP_H)
    assert st.json()["status"] == "QUEUED"
    rep = c.get("/gw3/dieu-phoi", headers=OP_H).json()
    assert rep["giao"] == 1 and rep["xac_nhan"] == 1 and rep["self_ack_possible"] is False


OP_H = {"Authorization": "Bearer op-t0k"}


def test_mission_restricted_agent_never_gets_task_without_mission_like_claim():
    """87783 (21/12, lô 7 9a9f14c): tác nhân chỉ có quyền nhiệm vụ M-1 không được giao việc không gắn nhiệm vụ
    (không thấy nội dung, không bị coi mất liên lạc), và việc M-1 đến sau được giao ngay. Giống hệt /claim."""
    c = Clock()
    gw, d = _setup(c)
    gw.register_worker("m1", "368", "6789", ["selftest"])
    d.heartbeat("m1", missions={"M-1"})
    free = d.submit("selftest", "368", {"seed": 1})                       # việc không gắn nhiệm vụ
    assert gw.task(free["task_id"])["status"] == "QUEUED"
    assert d.inbox("m1")["viec"] == []                                     # không thấy nội dung việc
    assert gw.claim("m1", frozenset({"M-1"})) is None                      # /claim cũng không giao việc này
    c.t += 11                                                              # quá accept_s: không có gì để thu hồi
    d.tick()
    assert "m1" not in d._down
    ok = d.submit("selftest", "368", {"seed": 2, "mission_key": "M-1"})
    t = gw.task(ok["task_id"])
    assert t["status"] == "LEASED" and t["executor"] == "m1"
    assert gw.task(free["task_id"])["status"] == "QUEUED"


def test_accepted_lease_expiry_is_reaped_each_tick_and_reassigned_without_duplicate():
    """6776 (21/12/2026): tác nhân nhận việc rồi mất liên lạc quá hạn lease → mỗi lượt điều phối tự thu hồi, giao lại
    cho tác nhân khác còn nhịp tim; tác nhân cũ quay lại với fence cũ bị từ chối (không thực thi trùng)."""
    c = Clock()
    gw, d = _setup(c)
    gw.register_worker("wA", "368", "6789", ["selftest"])
    gw.register_worker("wB", "3680", "6789", ["selftest"])
    d.heartbeat("wA")
    r = d.submit("selftest", "368", {"seed": 7})
    tid = r["task_id"]
    t = gw.task(tid)
    assert t["executor"] == "wA"
    fence_a = t["fence"]
    d.accept(tid, "wA", fence_a)
    assert gw.task(tid)["status"] == "LEASED"
    c.t += 61                                   # quá lease 60 giây; wA im lặng
    out = d.tick()                              # lượt điều phối (vòng nền) tự thu hồi, không chờ bộ giám sát
    assert out["lease_qua_han"] == 1 and d.metrics["lease_qua_han"] == 1
    t = gw.task(tid)
    assert t["status"] == "QUEUED" and t["attempts"] == 1 and t["lease_owner"] is None
    assert _ev(gw, tid, "LEASE_EXPIRED")[0]["worker_id"] == "wA"
    c.t += 3                                    # qua backoff 2 giây; wB gửi nhịp tim → được giao ngay
    d.heartbeat("wB")
    t = gw.task(tid)
    assert t["status"] == "LEASED" and t["executor"] == "wB" and t["fence"] > fence_a
    with pytest.raises(GatewayError):           # wA quay lại với fence cũ: bị từ chối
        gw.complete(tid, "wA", {"ok": True}, fence=fence_a)
    assert d.tick()["lease_qua_han"] == 0       # không thu hồi lại việc đang có chủ hợp lệ
    assert sum(1 for x in _ev(gw, tid, "TASK_LEASED")) == 2
