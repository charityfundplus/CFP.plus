"""P14 • Một luồng điều phối: điều kiện kích hoạt SBT • Team SBT • Tổng Team theo ID hiện hữu (HG 21/12/2026 04:37Z
mục 4, 5). Chỉ đọc: Registry + kho SBT + Gateway 3.0 + cổng Human Governance ghép thành một bảng điều kiện; không kích
hoạt, không cấp ID, Worker thực thi luôn TẮT. Trước khi có bản ghi, mọi điều kiện báo chưa đạt kèm ai làm."""
import pathlib

from fastapi.testclient import TestClient

from cfpq.api import create_app

REPO = pathlib.Path(__file__).resolve().parents[3]
LEADS = {"6789": "Lead SLT", "6788": "Lead STT", "6776": "Lead SPM"}
OP = {"Authorization": "Bearer op-t0k"}


def _app(tmp_path, hg=None):
    app = create_app("op-t0k", str(tmp_path / "gw3.db"), f"sqlite:///{tmp_path / 'sbt.db'}", str(REPO),
                     agent_auth=True, hg_token=hg)
    return app, TestClient(app)


def _dk(r):
    return {x["ma"]: x for x in r["dieu_kien"]}


def test_sbt_readiness_joins_registry_store_gateway_and_hg_gate(tmp_path):
    app, c = _app(tmp_path)
    r = c.get("/sbt/kich-hoat/368", headers=OP).json()
    d = _dk(r)
    assert d["id_hien_huu"]["dat"] and d["chu_nha"]["dat"]                # 368: ngoại lệ chủ nhà HG 17/12
    assert not d["sbt_3_nhanh"]["dat"] and r["trang_thai"] == "THIEU_DIEU_KIEN"
    assert r["worker_thuc_thi"] == "TAT" and r["kich_hoat"] is False
    assert all(x["ai_lam"] for x in r["dieu_kien"])
    # ID không có trong danh mục: không cấp mới, chỉ báo
    bad = _dk(c.get("/sbt/kich-hoat/98765432109876", headers=OP).json())
    assert not bad["id_hien_huu"]["dat"] and "không được cấp mới" in bad["id_hien_huu"]["ly_do"]
    # đủ dữ liệu kỹ thuật → SAN_SANG_TRINH_HG, nhưng cổng HG vẫn chưa (không HG TOKEN) và không kích hoạt
    assert c.post("/sbt", json={"id": "368", "leads": LEADS}, headers={**OP, "X-CFP-Branch": "6789"}).status_code == 201
    sup = {b: [{"agent": f"{b}-SBT-1", "role": "hỗ trợ"}] for b in LEADS}
    assert c.put("/sbt/368/team", json={"support": sup}, headers={**OP, "X-CFP-Branch": "6788"}).status_code == 200
    gw = app.state.gw3
    for b in LEADS:
        gw.register_worker(f"w368-{b}", "368", b, ["selftest"])
    r = c.get("/sbt/kich-hoat/368", headers=OP).json()
    d = _dk(r)
    assert d["sbt_3_nhanh"]["dat"] and d["team_goc"]["dat"]
    assert all(d[f"tac_nhan_{b}"]["dat"] for b in LEADS)
    assert not d["nhiem_vu"]["dat"] and r["trang_thai"] == "THIEU_DIEU_KIEN"   # chưa có mission_key
    assert not d["cong_hg"]["dat"] and r["kich_hoat"] is False
    # tác nhân mất nhịp tim (quá 15 giây) → điều kiện kết nối hỏng, giống bộ giao việc
    gw.clock = (lambda t0: (lambda: t0 + 30))(gw.clock())
    assert not _dk(c.get("/sbt/kich-hoat/368", headers=OP).json())["tac_nhan_6789"]["dat"]
    # chỉ đọc: không bản ghi nào được tạo thêm
    assert c.get("/sbt/368", headers=OP).json()["missions"] == []


def test_tong_team_readiness_lists_open_hg_decisions_and_never_activates(tmp_path):
    app, c = _app(tmp_path, hg="hg-s3cret")
    r = c.get("/sbt/kich-hoat/tong-team/368", headers=OP).json()
    d = _dk(r)
    assert not d["doi_hinh"]["dat"] and "chưa có đội hình" in d["doi_hinh"]["ly_do"]
    assert not d["hg_1"]["dat"] and "ID Tổng SBT" in d["hg_1"]["ly_do"]
    assert r["trang_thai"] == "THIEU_DIEU_KIEN" and r["kich_hoat"] is False and r["worker_thuc_thi"] == "TAT"
    assert _dk(r["chu_nha"])["cong_hg"]["dat"]       # có HG TOKEN cấu hình thì cổng báo đã có
    assert c.get("/sbt/kich-hoat/368").status_code in (401, 403)       # không token: bị từ chối


def test_store_or_gateway_read_error_is_reported_not_shown_as_missing_record(tmp_path, monkeypatch):
    """87783 (Lô 13): lỗi đọc kho SBT (ví dụ mất kết nối CSDL) phải báo lỗi 503, không báo "chưa có bản ghi"."""
    from sqlalchemy.exc import OperationalError
    app, c = _app(tmp_path)
    store = app.state.sbt_store

    def hong(*a, **k):
        raise OperationalError("SELECT", {}, Exception("mất kết nối"))
    monkeypatch.setattr(store, "get_sbt", hong)
    r = c.get("/sbt/kich-hoat/368", headers=OP)
    assert r.status_code == 503 and "không được coi là thiếu bản ghi" in r.json()["detail"]
    assert c.get("/sbt/kich-hoat/tong-team/368", headers=OP).status_code == 503
    monkeypatch.undo()
    monkeypatch.setattr(store, "formation", hong)
    assert c.get("/sbt/kich-hoat/tong-team/368", headers=OP).status_code == 503
    monkeypatch.setattr(app.state.gw3, "workers", lambda: (_ for _ in ()).throw(RuntimeError("gw")))
    assert c.get("/sbt/kich-hoat/368", headers=OP).status_code == 503


def test_6776_6789_6788_pages_make_them_host_eligible(tmp_path):
    """HG 21/12/2026 05:22Z: trang ID 6776, 6789, 6788 theo Registry → điều kiện chủ nhà của bảng kích hoạt đạt.
    Phần SBT, Team, nhiệm vụ, tác nhân, cổng HG vẫn chưa: không miễn điều kiện nghiệm thu."""
    app, c = _app(tmp_path)
    for i in ("6776", "6789", "6788"):
        d = _dk(c.get(f"/sbt/kich-hoat/{i}", headers=OP).json())
        assert d["id_hien_huu"]["dat"] and d["chu_nha"]["dat"], i
        assert not d["sbt_3_nhanh"]["dat"] and not d["cong_hg"]["dat"]
