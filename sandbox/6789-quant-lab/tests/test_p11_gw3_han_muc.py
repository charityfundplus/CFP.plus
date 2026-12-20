"""P11 • Gateway 3.0 • hạn mức và năng lực SI AI ở phía máy chủ (chỉ đạo 20/12/2026 21:41Z mục 3, đề xuất 6776).

Giới hạn việc mỗi giờ (60 phút trượt) và việc đồng thời theo SBT thực thi, nhánh và Team, đọc từ khối "han_muc" của
cấu hình chung config/sbt_mau.json, báo qua /gw3/status. Không thêm bảng, dịch vụ hay quyền CSDL: đếm từ tasks,
workers và audit sẵn có. Không cấu hình = không giới hạn (hành vi cũ). Chạy cả SQLite và PostgreSQL
(tests/test_p6_gw3_pg.py nhập lại tệp này).
"""
import json
import pathlib

import pytest

from cfpq.gw3.core import Gateway3, GatewayError, load_han_muc


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def _gw(c, hm, workers=(("a", "368", "6789", 4),)):
    gw = Gateway3(":memory:", clock=c, lease_s=600.0, backoff_s=1.0, han_muc=hm)
    for wid, sbt, br, ml in workers:
        gw.register_worker(wid, sbt, br, ["selftest"], max_leases=ml)
    return gw


def _fill(gw, n, branch=None, tag="x"):
    return [gw.submit("selftest", "368", {"seed": f"{tag}{i}"}, branch=branch)["task_id"] for i in range(n)]


def _row(gw, scope, key):
    return next(r for r in gw.status()["han_muc"]["pham_vi"] if (r["pham_vi"], r["id"]) == (scope, key))


def test_no_config_means_no_limit_as_before():
    c = Clock()
    gw = _gw(c, None, workers=(("a", "368", "6789", 16),))
    _fill(gw, 10)
    assert len(gw.claim_many("a", 16)) == 10
    assert gw.status()["han_muc"] == {"cau_hinh": False}


def test_concurrency_per_sbt_blocks_then_frees_after_complete():
    c = Clock()
    gw = _gw(c, {"mac_dinh_sbt": {"dong_thoi": 2}})
    _fill(gw, 5)
    t1, t2 = gw.claim("a"), gw.claim("a")
    assert t1 and t2 and gw.claim("a") is None                  # max_leases 4, nhưng hạn mức SBT 2
    r = _row(gw, "sbt", "368")
    assert r["dong_thoi"] == {"gioi_han": 2, "dang_dung": 2, "con_lai": 0}
    gw.complete(t1["task_id"], "a", {"ok": True}, fence=t1["fence"])
    assert gw.claim("a") is not None


def test_hourly_limit_sliding_window():
    c = Clock()
    gw = _gw(c, {"mac_dinh_sbt": {"viec_moi_gio": 3}})
    _fill(gw, 6)
    for _ in range(3):
        t = gw.claim("a")
        gw.complete(t["task_id"], "a", {"ok": True}, fence=t["fence"])
        c.t += 60
    assert gw.claim("a") is None                                # 3 lần nhận trong 60 phút
    assert _row(gw, "sbt", "368")["viec_moi_gio"]["dang_dung"] == 3
    c.t += 3600 - 180 + 1                                       # lần nhận đầu ra khỏi cửa sổ
    assert gw.claim("a") is not None
    assert gw.claim("a") is None


def test_branch_scope_shared_across_sbts_other_branch_free():
    c = Clock()
    gw = _gw(c, {"nhanh": {"6789": {"dong_thoi": 1}}},
             workers=(("a", "368", "6789", 4), ("b", "3680", "6789", 4), ("z", "22682", "6776", 4)))
    _fill(gw, 4)
    assert gw.claim("a") is not None
    assert gw.claim("b") is None                                # cùng nhánh 6789, đã dùng 1/1
    assert gw.claim("z") is not None                            # nhánh 6776 không cấu hình
    assert _row(gw, "nhanh", "6789")["dong_thoi"]["dang_dung"] == 1


def test_team_scope_counts_host_and_members_only():
    c = Clock()
    hm = {"team": {"368": {"thanh_vien": ["3680"], "viec_moi_gio": 2}}}
    gw = _gw(c, hm, workers=(("a", "368", "6789", 4), ("b", "3680", "6788", 4), ("o", "22682", "6789", 4)))
    _fill(gw, 6)
    assert gw.claim("a") and gw.claim("b")
    assert gw.claim("a") is None and gw.claim("b") is None      # Team 368 = 368 + 3680, đã nhận 2/2 trong giờ
    assert gw.claim("o") is not None                            # 22682 ngoài Team
    r = _row(gw, "team", "368")
    assert r["thanh_vien"] == ["368", "3680"] and r["viec_moi_gio"]["dang_dung"] == 2


def test_claim_many_capped_by_remaining_quota_and_sbt_override():
    c = Clock()
    gw = _gw(c, {"mac_dinh_sbt": {"dong_thoi": 1}, "sbt": {"368": {"dong_thoi": 3}}},
             workers=(("a", "368", "6789", 16), ("b", "3680", "6789", 16)))
    _fill(gw, 10)
    assert len(gw.claim_many("a", 16)) == 3                     # ghi đè theo ID: 3
    assert len(gw.claim_many("b", 16)) == 1                     # mặc định: 1
    assert gw.claim_many("a", 16) == [] and gw.claim("b") is None


def test_quota_limit_zero_stops_scope_and_reaped_lease_frees_slot():
    c = Clock()
    gw = _gw(c, {"mac_dinh_sbt": {"dong_thoi": 1}})
    _fill(gw, 2)
    t = gw.claim("a")
    assert gw.claim("a") is None
    c.t += 601                                                  # lease quá hạn → claim tự thu hồi, chỗ được trả lại
    t2 = gw.claim("a")
    assert t2 is not None
    gw0 = _gw(Clock(), {"nhanh": {"6789": {"viec_moi_gio": 0}}})
    _fill(gw0, 1)
    assert gw0.claim("a") is None                               # 0 = tạm dừng nhánh
    assert t["task_id"]


@pytest.mark.parametrize("bad, msg", [
    ({"la": 1}, "khoá lạ"),
    ({"nhanh": {"9999": {"dong_thoi": 1}}}, "không thuộc"),
    ({"sbt": {"abc": {"dong_thoi": 1}}}, "không phải ID Số"),
    ({"mac_dinh_sbt": {"dong_thoi": -1}}, "0..1000000"),
    ({"mac_dinh_sbt": {"dong_thoi": True}}, "0..1000000"),
    ({"mac_dinh_sbt": {"khac": 1}}, "chỉ nhận"),
    ({"mac_dinh_sbt": {}}, "chỉ nhận"),
    ({"team": {"368": {"viec_moi_gio": 1}}}, "thanh_vien"),
    ({"team": {"368": {"thanh_vien": ["3680"]}}}, "chỉ nhận"),
])
def test_config_validation_fails_closed(bad, msg):
    with pytest.raises(GatewayError, match=msg):
        load_han_muc(bad)


def test_config_ids_must_exist_no_new_ids():
    known = {"368", "3680"}.__contains__
    load_han_muc({"team": {"368": {"thanh_vien": ["3680"], "dong_thoi": 1}}}, known)
    with pytest.raises(GatewayError, match="không cấp ID mới"):
        load_han_muc({"team": {"368": {"thanh_vien": ["99999999"], "dong_thoi": 1}}}, known)
    with pytest.raises(GatewayError, match="không cấp ID mới"):
        load_han_muc({"sbt": {"99999999": {"dong_thoi": 1}}}, known)


def test_shared_config_block_loads_and_status_via_api():
    from fastapi.testclient import TestClient
    from cfpq.api import create_app, han_muc_from_config
    root = pathlib.Path(__file__).resolve().parents[1]
    cfg = json.loads((root / "config" / "sbt_mau.json").read_text(encoding="utf-8"))
    assert han_muc_from_config(str(root / "config" / "sbt_mau.json")) == cfg["han_muc"]
    parsed = load_han_muc(cfg["han_muc"])
    assert set(parsed["nhanh"]) == {"6789", "6788", "6776"} and parsed["team"] == {}
    app = create_app("op-test", han_muc=cfg["han_muc"], legacy_shared_token=True)
    r = TestClient(app).get("/gw3/status", headers={"Authorization": "Bearer op-test"})
    assert r.status_code == 200
    hm = r.json()["han_muc"]
    assert hm["cau_hinh"] is True and hm["mac_dinh_sbt"] == cfg["han_muc"]["mac_dinh_sbt"]
    assert {(x["pham_vi"], x["id"]) for x in hm["pham_vi"]} >= {("nhanh", "6789"), ("nhanh", "6788"), ("nhanh", "6776")}
    with pytest.raises(GatewayError):
        create_app("op-test", han_muc={"nhanh": {"1": {"dong_thoi": 1}}}, legacy_shared_token=True)


def test_incremental_counter_matches_sql_status_while_window_slides():
    """Bộ đếm tăng dần của đường nhận việc phải khớp số đếm SQL của /gw3/status khi cửa sổ 60 phút trượt."""
    c = Clock()
    gw = _gw(c, {"mac_dinh_sbt": {"viec_moi_gio": 1000}, "nhanh": {"6789": {"viec_moi_gio": 1000}}},
             workers=(("a", "368", "6789", 4), ("b", "3680", "6789", 4)))
    _fill(gw, 60)
    for step in range(30):
        for wid in ("a", "b"):
            t = gw.claim(wid)
            if t:
                gw.complete(t["task_id"], wid, {"ok": True}, fence=t["fence"])
        c.t += 300                                               # 30 bước × 5 phút: cửa sổ trượt qua nhiều dòng
        gw._tx()
        try:
            gw._hm_sync(c.t)
            gw.db.execute("COMMIT")
        except Exception:
            gw.db.execute("ROLLBACK")
            raise
        st = {(r["pham_vi"], r["id"]): r["viec_moi_gio"]["dang_dung"] for r in gw.status()["han_muc"]["pham_vi"]}
        cache = gw._hm_cache
        assert st[("sbt", "368")] == cache["sbt"]["368"] and st[("sbt", "3680")] == cache["sbt"]["3680"], step
        assert st[("nhanh", "6789")] == cache["worker"]["a"] + cache["worker"]["b"], step


def test_two_gateway_instances_share_quota_through_db(tmp_path):
    """Hai tiến trình Gateway trên cùng kho: hạn mức tính trên dữ liệu chung, không theo bộ nhớ của từng tiến trình."""
    c = Clock()
    hm = {"mac_dinh_sbt": {"viec_moi_gio": 3}}
    db = str(tmp_path / "g.db")
    g1 = Gateway3(db, clock=c, lease_s=600.0, han_muc=hm)
    g1.register_worker("a", "368", "6789", ["selftest"], max_leases=4)
    g1.register_worker("b", "368", "6789", ["selftest"], max_leases=4)
    g2 = Gateway3(db, clock=c, lease_s=600.0, han_muc=hm)
    _fill(g1, 6)
    assert g1.claim("a") and g1.claim("a")                       # g1 nhận 2
    assert g2.claim("b") is not None                             # g2 thấy 2 của g1, còn 1
    assert g1.claim("a") is None and g2.claim("b") is None       # SBT 368 đã đủ 3 trong giờ
