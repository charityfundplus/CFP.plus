"""P2 • 1 Siêu Bộ Tam • 1 Team • 1 Tổng Team 111 • Gateway 3.0 tự chủ • quy mô 366 / 249×10×10 / 200."""

import pathlib
import sqlite3
import time

import pytest
from fastapi.testclient import TestClient

from cfpq.api import create_app
from cfpq.core import ModelError
from cfpq.gw3 import Gateway3, GatewayError, drain, run_once
from cfpq.sbt import TONG_TEAM_SIZE, Member, SieuBoTam, TeamSieuBoTam, TongTeam, check_registry, existing_ids

REPO = pathlib.Path(__file__).resolve().parents[3]
LEADS = {"6789": "Lead SLT", "6788": "Lead STT", "6776": "Lead SPM"}


def team(i: str) -> TeamSieuBoTam:
    sup = {b: [Member(f"{b}-SBT-{k}", "hỗ trợ chuyên sâu") for k in range(2)] for b in LEADS}
    return TeamSieuBoTam(SieuBoTam(i, dict(LEADS)), sup)


@pytest.fixture(scope="module")
def existing():
    ids = existing_ids.load(REPO)
    usable = sorted(i for i, v in ids.items() if v["has_page"] and not v["conflict_range"])
    return set(ids), usable


# ---------------- 1 Siêu Bộ Tam ----------------
def test_one_sieu_bo_tam_principle():
    s = SieuBoTam("6984", dict(LEADS))
    assert s.host_team == "6984" and s.link_mau == s.website == "https://cfp.plus/6984"
    assert s.chapter == "6" and s.group == "246"
    assert s.decide({"6789": True, "6788": True, "6776": True})
    assert not s.decide({"6789": True, "6788": True})                    # thiếu 1 nhánh = không thông qua
    assert not s.decide({"6789": False, "6788": True, "6776": True})     # ngang quyền: không nhánh nào bị bỏ qua


@pytest.mark.parametrize("bad", [
    lambda: SieuBoTam("6984", {"6789": "a", "6788": "b"}),                # thiếu nhánh
    lambda: SieuBoTam("69a4", dict(LEADS)),
    lambda: SieuBoTam("6984", {**LEADS, "6776": ""}),
    lambda: SieuBoTam("6984", dict(LEADS)).decide({"9999": True}),
])
def test_sieu_bo_tam_rejects(bad):
    with pytest.raises(ModelError):
        bad()


def test_leading_zero_kept_and_link_unique():
    errs = check_registry([SieuBoTam("069", dict(LEADS)), SieuBoTam("69", {"6789": "x", "6788": "y", "6776": "z"})])
    assert errs == []                                                     # 069 ≠ 69


def test_one_agent_cannot_lead_two_branches():
    s = SieuBoTam("6984", {"6789": "X", "6788": "X", "6776": "Y"})
    assert any("nhiều nhánh" in e for e in check_registry([s]))


def test_registry_duplicate_and_wrong_link_detected():
    a = SieuBoTam("6984", dict(LEADS))
    b = SieuBoTam("6986", dict(LEADS), link_mau="https://cfp.plus/6984")
    errs = check_registry([a, a, b])
    assert any("TRÙNG ID" in e for e in errs) and any("Link Mẫu phải là" in e for e in errs)


# ---------------- 1 Team Siêu Bộ Tam (Team trong Team) ----------------
def test_team_in_team_validates():
    team("6984").validate()
    t = team("6984"); t.support["6776"] = []
    with pytest.raises(ModelError):
        t.validate()
    t = team("6984"); t.support["6789"] = [Member(f"m{k}", "r") for k in range(7)]
    with pytest.raises(ModelError):                                       # 7 so với 2 → mất cân bằng ngang quyền
        t.validate()


# ---------------- 1 Tổng Team 111 Siêu Bộ Tam (ID hiện hữu thật trong kho) ----------------
def test_tong_team_111_from_existing_ids(existing):
    all_ids, usable = existing
    assert len(usable) >= TONG_TEAM_SIZE
    tt = TongTeam("Tổng Team thử nghiệm (DRY-RUN)", "6789", [team(i) for i in usable[:TONG_TEAM_SIZE]])
    tt.validate(all_ids)
    cov = tt.coverage()
    assert sum(cov["by_chapter"].values()) == 111
    assert sum(cov["theo_registry"]["by_chapter"].values()) == sum(cov["theo_registry"]["by_group"].values()) == 111


def test_tong_team_rejects_wrong_size_duplicates_and_new_ids(existing):
    all_ids, usable = existing
    with pytest.raises(ModelError):
        TongTeam("x", "6789", [team(i) for i in usable[:110]]).validate(all_ids)
    dup = usable[:110] + [usable[0]]
    with pytest.raises(ModelError):
        TongTeam("x", "6789", [team(i) for i in dup]).validate(all_ids)
    fresh = next(str(n) for n in range(10**9, 10**9 + 1000) if str(n) not in all_ids)
    with pytest.raises(ModelError, match="không được cấp mới"):
        TongTeam("x", "6789", [team(i) for i in usable[:110] + [fresh]]).validate(all_ids)


# ---------------- quy mô: 249 × 10 × 10 = 24.900 (ID tổng hợp, chỉ trong bộ nhớ) ----------------
def test_scale_24900_invariants_fast():
    synth = [SieuBoTam(f"{a:03d}{b}{c}", dict(LEADS)) for a in range(249) for b in range(10) for c in range(10)]
    assert len(synth) == 249 * 10 * 10 == 24_900
    t = time.perf_counter()
    assert check_registry(synth) == []
    assert time.perf_counter() - t < 5
    assert any("TRÙNG ID" in e for e in check_registry(synth + [synth[123]]))


# ---------------- Gateway 3.0 ----------------
class Clock:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t


def gw_with_workers(**kw):
    gw = Gateway3(**kw)
    caps = ["health_seir", "education_irt", "community_queue", "life_cusum", "space_orbit", "kyle", "selftest"]
    gw.register_worker("exec-6789", "6789", "6789", caps)
    gw.register_worker("exec-6788", "6788", "6788", caps)
    gw.register_worker("exec-6776", "6776", "6776", caps)
    return gw


def test_gw3_end_to_end_priority_domains_with_independent_review():
    gw = gw_with_workers()
    tids = [gw.submit(k, "6984", {"seed": 7, "params": {}})["task_id"]
            for k in ("health_seir", "education_irt", "community_queue", "life_cusum", "space_orbit")]
    assert drain(gw, ["exec-6789", "exec-6788", "exec-6776"]) == 5
    for tid in tids:
        t = gw.task(tid)
        assert t["status"] == "REVIEW_REQUIRED" and t["result"]["all_checks_pass"]
        other = next(w for w in ("exec-6789", "exec-6788", "exec-6776") if w != t["executor"])
        with pytest.raises(GatewayError, match="Không độc lập"):
            gw.review(tid, t["executor"], "PASS")
        assert gw.review(tid, other, "PASS") == "REVIEWED_PASS"
    st = gw.status()
    assert st["counts"]["REVIEWED_PASS"] == 5 and st["audit"]["ok"] and st["self_ack_possible"] is False
    assert "COMPLETED" not in st["counts"]


def test_gw3_owner_cannot_review_own_task():
    gw = gw_with_workers()
    gw.register_worker("owner-rev", "6984", "6788", ["selftest"])
    tid = gw.submit("selftest", "6984", {"seed": 1})["task_id"]
    run_once(gw, "exec-6789")
    with pytest.raises(GatewayError):
        gw.review(tid, "owner-rev", "PASS")


def test_gw3_anti_overlap():
    gw = gw_with_workers()
    a = gw.submit("selftest", "6984", {"seed": 1}, idem_key="K1")
    assert gw.submit("selftest", "6984", {"seed": 99}, idem_key="K1")["duplicate"]            # cùng khoá
    with pytest.raises(GatewayError, match="OVERLAP"):
        gw.submit("selftest", "6984", {"seed": 1}, idem_key="K2")                                # cùng nội dung đang chạy
    gw.register_worker("solo", "6776", "6776", ["selftest"], max_leases=1)
    gw.submit("selftest", "6984", {"seed": 2})
    assert gw.claim("solo") is not None and gw.claim("solo") is None                            # 1 lease mỗi lúc
    assert a["status"] == "QUEUED"


def test_gw3_branch_routing():
    gw = gw_with_workers()
    tid = gw.submit("selftest", "6984", {"seed": 5}, branch="6776")["task_id"]
    assert gw.claim("exec-6789") is None and gw.claim("exec-6788") is None
    assert gw.claim("exec-6776")["task_id"] == tid


def test_gw3_self_healing_lease_expiry_retry_then_block():
    clk = Clock()
    gw = gw_with_workers(clock=clk, lease_s=60, backoff_s=10)
    tid = gw.submit("selftest", "6984", {"seed": 3}, max_attempts=2)["task_id"]
    gw.claim("exec-6789")
    clk.t += 61                                                            # tác nhân "chết"
    assert gw.reap_expired() == 1 and gw.task(tid)["status"] == "QUEUED"
    with pytest.raises(GatewayError):                                      # lease cũ không còn hiệu lực
        gw.complete(tid, "exec-6789", {})
    assert gw.claim("exec-6788") is None                                   # đang lùi 10 s
    clk.t += 11
    assert gw.claim("exec-6788")["task_id"] == tid
    clk.t += 61
    gw.reap_expired()
    t = gw.task(tid)
    assert t["status"] == "BLOCKED" and t["attempts"] == 2 and "LEASE_EXPIRED" in t["last_error"]


def test_gw3_bad_input_blocked_without_retry():
    gw = gw_with_workers()
    tid = gw.submit("kyle", "6984", {"seed": 1, "params": {"sigma_u": -1}})["task_id"]
    assert run_once(gw, "exec-6789")["status"] == "BLOCKED"
    assert gw.task(tid)["attempts"] == 1


def test_gw3_audit_tamper_detected():
    gw = gw_with_workers()
    gw.submit("selftest", "6984", {"seed": 1})
    assert gw.verify_audit()["ok"]
    gw.db.execute("UPDATE audit SET data='{\"x\":1}' WHERE seq=2")
    assert not gw.verify_audit()["ok"]


def test_gw3_backup_restore(tmp_path):
    db = tmp_path / "gw3.db"
    gw = gw_with_workers(path=db)
    tid = gw.submit("health_seir", "6984", {"seed": 2})["task_id"]
    run_once(gw, "exec-6789")
    b = gw.backup(tmp_path / "bk.db")
    with pytest.raises(GatewayError):
        gw.backup(tmp_path / "bk.db")                                      # không ghi đè
    g2 = Gateway3.restore(b["file"], tmp_path / "restored.db")
    assert g2.task(tid)["status"] == "REVIEW_REQUIRED" and g2.verify_audit()["ok"]
    with pytest.raises(GatewayError):
        Gateway3.restore(b["file"], tmp_path / "restored.db")              # đích đã tồn tại
    raw = bytearray((tmp_path / "bk.db").read_bytes()); raw[-1] ^= 1
    (tmp_path / "bk2.db").write_bytes(raw)
    (tmp_path / "bk2.db.sha256").write_text((tmp_path / "bk.db.sha256").read_text())
    with pytest.raises(GatewayError, match="SHA256"):
        Gateway3.restore(tmp_path / "bk2.db", tmp_path / "r2.db")
    assert db.exists() and (tmp_path / "bk.db").exists()                  # không xoá dữ liệu


def test_gw3_persists_across_restart(tmp_path):
    db = tmp_path / "gw3.db"
    gw = gw_with_workers(path=db)
    tid = gw.submit("selftest", "6984", {"seed": 9})["task_id"]
    gw.db.close()
    gw2 = Gateway3(db)
    assert gw2.task(tid)["status"] == "QUEUED" and gw2.verify_audit()["ok"]


# ---------------- quy mô vận hành: 366 Team Ngày • 200 Dự án gốc • 24.900 việc ----------------
def test_gw3_366_day_teams_and_200_root_projects():
    gw = Gateway3()
    workers = []
    for b in ("6789", "6788", "6776"):
        for k in range(3):                                                 # 9 tác nhân, 3 mỗi nhánh
            w = f"{b}-w{k}"
            gw.register_worker(w, b, b, ["selftest"])
            workers.append(w)
    for day in range(1, 367):
        gw.submit("selftest", "366", {"seed": day, "params": {"team_ngay": day}}, idem_key=f"DAY-{day:03d}")
    for proj in range(1, 201):
        for step in range(3):
            gw.submit("selftest", "6789", {"seed": proj * 10 + step, "params": {"du_an_goc": proj, "buoc": step}},
                      idem_key=f"DA-{proj:03d}-{step}", branch=("6789", "6788", "6776")[step])
    # gửi lại toàn bộ → không tạo trùng
    for day in range(1, 367):
        assert gw.submit("selftest", "366", {"seed": day}, idem_key=f"DAY-{day:03d}")["duplicate"]
    assert drain(gw, workers) == 366 + 600
    st = gw.status()
    assert st["counts"]["REVIEW_REQUIRED"] == 966 and st["audit"]["ok"]
    per = {r[0]: r[1] for r in gw.db.execute("SELECT executor, COUNT(*) FROM tasks GROUP BY executor")}
    assert len(per) == 9 and max(per.values()) - min(per.values()) <= 120   # tải chia đều hợp lý


def test_gw3_throughput_24900_tasks():
    gw = Gateway3()
    for b in ("6789", "6788", "6776"):
        gw.register_worker(f"{b}-w", b, b, ["selftest"])
    t = time.perf_counter()
    for a in range(249):
        for b in range(10):
            for c in range(10):
                gw.submit("selftest", "6789", {"seed": a * 100 + b * 10 + c}, idem_key=f"{a:03d}{b}{c}")
    assert drain(gw, ["6789-w", "6788-w", "6776-w"]) == 24_900
    elapsed = time.perf_counter() - t
    assert gw.status()["counts"]["REVIEW_REQUIRED"] == 24_900 and gw.verify_audit()["entries"] == 3 + 24_900 * 3
    assert elapsed < 60


# ---------------- API ----------------
def test_gw3_api_flow():
    c = TestClient(create_app("tok", legacy_shared_token=True))
    H = {"Authorization": "Bearer tok"}
    for w, b in (("a", "6789"), ("b", "6788")):
        assert c.post("/gw3/workers", headers=H, json={"worker_id": w, "sbt_id": b, "branch": b,
                                                       "capabilities": ["health_seir"]}).status_code == 200
    assert c.post("/gw3/workers", headers=H, json={"worker_id": "z", "sbt_id": "1", "branch": "6789",
                                                   "capabilities": ["rm_rf"]}).status_code == 422
    tid = c.post("/gw3/tasks", headers=H, json={"kind": "health_seir", "owner_sbt": "6984", "seed": 1}).json()["task_id"]
    assert c.post("/gw3/tasks", headers=H, json={"kind": "health_seir", "owner_sbt": "6984", "seed": 1,
                                                 "idem_key": "other"}).status_code == 409   # OVERLAP
    assert c.post("/gw3/workers/a/run-once", headers=H).json()["status"] == "REVIEW_REQUIRED"
    assert c.post(f"/gw3/tasks/{tid}/review", headers=H, json={"reviewer_worker": "a", "verdict": "PASS"}).status_code == 409
    assert c.post(f"/gw3/tasks/{tid}/review", headers=H,
                  json={"reviewer_worker": "b", "verdict": "PASS"}).json()["status"] == "REVIEWED_PASS"
    assert c.get("/gw3/status", headers=H).json()["audit"]["ok"]
    assert c.get("/gw3/status").status_code in (401, 422)
