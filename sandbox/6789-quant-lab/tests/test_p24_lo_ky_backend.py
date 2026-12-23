"""Lô 26 (HG 23/12/2026 02:19Z "Chọn phương án LÔ CÓ CHỮ KÝ"; 02:38Z thu hồi / thay khóa, phục hồi, chống phát lại xuyên Local
và Cloud): đưa lô ký cfp-lo-ky/1 và lệnh khóa cfp-lenh-khoa/1 (định dạng 6788, bản 2) vào Backend. Máy chủ KHÔNG có CFPQ_HG_TOKEN,
chỉ có khóa công khai được ghim vân tay. Route POST /auth/hg-lots, /auth/hg-key-commands, GET /auth/hg-lots/status; tạo nhiệm vụ
(write_noncanonical, có hạn theo lô) và thu hồi đi qua lô ký; quyết định đề xuất bảng vận hành qua cfp-quyet-dinh/1; giới hạn tần suất;
cổng X-HG-Token cũ đóng (503). Migration bốn bảng sổ (chỉ soạn, áp thật cần HG duyệt). Chữ ký bằng ssh-keygen thật."""
import base64
import difflib
import json
import os
import shutil
import subprocess
import time
import uuid

import pytest
from fastapi.testclient import TestClient

from cfpq.api import create_app
from cfpq.lo_ky import KhoLoChuaSan, gio_kho, sql_migration, van_tay
from tests.test_p3_agent_auth import LEADS, OP, REPO, bearer, tok

pytestmark = pytest.mark.skipif(not shutil.which("ssh-keygen"), reason="cần ssh-keygen (OpenSSH)")
MT = "cfp-sandbox-thu"
PG = os.getenv("CFPQ_TEST_PG_URL")


def _khoa(d, ten):
    f = os.path.join(d, ten)
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", ten, "-f", f], check=True)
    pub = open(f + ".pub").read().strip()
    return f, pub, van_tay(base64.b64decode(pub.split()[1]))


def _ky(d, f, b, ns="cfp-hg-lo@cfp.plus"):
    p = os.path.join(d, f"lo-{uuid.uuid4().hex[:8]}.json")
    open(p, "wb").write(b)
    subprocess.run(["ssh-keygen", "-q", "-Y", "sign", "-f", f, "-n", ns, p], check=True, capture_output=True)
    return open(p + ".sig").read()


def _lo(k, so, cap=(), thu_hoi=()):
    now = time.time()
    return json.dumps({"schema": "cfp-lo-ky/1", "lo_id": str(uuid.uuid4()), "moi_truong": MT, "khoa": k[2], "so_thu_tu": so,
                       "ky_luc": now, "hieu_luc_den": now + 3600, "ttl_s": 3600, "ly_do": "Lô thử Backend",
                       "cap": list(cap), "thu_hoi": list(thu_hoi)}, ensure_ascii=False).encode()


def _lenh(k, so, thu_hoi=(), them=(), thu_hoi_quyen=False):
    now = time.time()
    return json.dumps({"schema": "cfp-lenh-khoa/1", "lo_id": str(uuid.uuid4()), "moi_truong": MT, "khoa": k[2], "so_thu_tu": so,
                       "ky_luc": now, "hieu_luc_den": now + 3600, "ly_do": "Lệnh khóa thử", "thu_hoi": list(thu_hoi),
                       "them": list(them), "thu_hoi_quyen": thu_hoi_quyen}, ensure_ascii=False).encode()


def _gui(c, b, sig, h=OP, duong="/auth/hg-lots"):
    return c.post(duong, json={"lo_b64": base64.b64encode(b).decode(), "sig": sig}, headers=h)


def _gui_lenh(c, b, sig):
    return _gui(c, b, sig, duong="/auth/hg-key-commands")


def _ghim(mp, ky=(), ph=()):
    import cfpq.lo_ky as lk
    mp.setattr(lk, "HG_VAN_TAY_GHIM", frozenset(ky))
    mp.setattr(lk, "HG_VAN_TAY_PHUC_HOI_GHIM", frozenset(ph))


@pytest.fixture
def he(tmp_path, monkeypatch):
    k = _khoa(str(tmp_path), "hg-a")
    kR = _khoa(str(tmp_path), "hg-phuc-hoi")
    _ghim(monkeypatch, {k[2]}, {kR[2]})                               # ghim trong mã (ca kiểm thay hằng số)
    app = create_app("op-t0k", str(tmp_path / "gw3.db"), f"sqlite:///{tmp_path / 'sbt.db'}", str(REPO), agent_auth=True,
                     hg_token=None, hg_khoa_cong_khai=k[1] + "\nrac", hg_moi_truong=MT, hg_khoa_phuc_hoi=kR[1])
    c = TestClient(app)
    sup = {b: [{"agent": f"{b}-SBT-{i}", "role": "hỗ trợ"} for i in range(2)] for b in LEADS}
    for i in ("368", "3680"):
        assert c.post("/sbt", json={"id": i, "leads": LEADS}, headers={**OP, "X-CFP-Branch": "6789"}).status_code == 201
        assert c.put(f"/sbt/{i}/team", json={"support": sup}, headers={**OP, "X-CFP-Branch": "6788"}).status_code == 200
    return {"c": c, "k": k, "R": kR, "d": str(tmp_path), "auth": app.state.agent_auth, "app": app}


def test_khong_co_CFPQ_HG_TOKEN_tao_nhiem_vu_cap_va_thu_hoi_deu_qua_lo_ky(he):
    c, k, d = he["c"], he["k"], he["d"]
    assert he["auth"].hg_token is None
    lead = bearer(tok(c, "Lead SLT", "368", "6789").json())
    # cổng X-HG-Token cũ đóng hẳn
    assert c.post("/auth/hg-grants", json={"credential_id": "x", "scope": "write_noncanonical", "hg_ref": "HG-X"},
                  headers={"X-HG-Token": "bat-ky"}).status_code == 503
    # 1. lô cấp write_noncanonical cho người dẫn dắt → tạo nhiệm vụ
    b1 = _lo(k, 1, cap=[{"agent": "Lead SLT", "sbt_id": "368", "branch": "6789", "scope": "write_noncanonical"}])
    r1 = _gui(c, b1, _ky(d, k[0], b1))
    assert r1.status_code == 200, r1.text
    m = c.post("/sbt/368/missions", json={"title": "Nhiệm vụ tạo qua lô ký"}, headers=lead)
    assert m.status_code in (200, 201), m.text
    mk_ = m.json()["mission_key"]
    # 2. lô thu hồi write_noncanonical vừa cấp và cấp execute_approved tách người
    tok(c, "6789-SBT-0", "368", "6789")
    tok(c, "6788-SBT-0", "3680", "6788")
    b2 = _lo(k, 2, thu_hoi=r1.json()["grant_ids"], cap=[
        {"agent": "6789-SBT-0", "sbt_id": "368", "branch": "6789", "scope": "execute_approved", "role": "executor",
         "mission_key": mk_},
        {"agent": "6788-SBT-0", "sbt_id": "3680", "branch": "6788", "scope": "execute_approved", "role": "reviewer",
         "mission_key": mk_}])
    r2 = _gui(c, b2, _ky(d, k[0], b2))
    assert r2.status_code == 200, r2.text
    assert r2.json()["da_cap"] == 2 and r2.json()["da_thu_hoi"] == 1
    assert c.post("/sbt/368/missions", json={"title": "Không còn quyền"}, headers=lead).status_code == 403
    # 3. phát lại lô 2 → 403
    assert _gui(c, b2, _ky(d, k[0], b2)).status_code == 403


def test_route_can_token_van_hanh_va_tu_choi_dung_ma(he):
    c, k, d = he["c"], he["k"], he["d"]
    b = _lo(k, 1, cap=[{"agent": "Lead SLT", "sbt_id": "368", "branch": "6789", "scope": "write_noncanonical"}])
    s = _ky(d, k[0], b)
    assert _gui(c, b, s, h={}).status_code in (401, 503)                     # không token vận hành: không vào được
    assert c.post("/auth/hg-lots", json={"lo_b64": "khong-phai-base64!!", "sig": s}, headers=OP).status_code == 422
    sua = b.replace(b"write_noncanonical", b"write_noncanonicaL")
    assert _gui(c, sua, s).status_code == 403                                 # sửa một byte
    tok(c, "Lead SLT", "368", "6789")
    assert _gui(c, b, s).status_code == 200


def test_chua_co_khoa_hoac_moi_truong_hoac_chua_ghim_la_503(tmp_path, monkeypatch):
    k = _khoa(str(tmp_path), "hg-a")
    for ghim, kw in ((({k[2]}, ()), {"hg_khoa_cong_khai": None, "hg_moi_truong": MT}),
                     (({k[2]}, ()), {"hg_khoa_cong_khai": k[1], "hg_moi_truong": None}),
                     (((), ()), {"hg_khoa_cong_khai": k[1], "hg_moi_truong": MT}),          # mã chưa ghim vân tay nào → đóng
                     (({k[2]}, {k[2]}), {"hg_khoa_cong_khai": k[1], "hg_moi_truong": MT, "hg_khoa_phuc_hoi": k[1]})):
        _ghim(monkeypatch, *ghim)
        app = create_app("op-t0k", str(tmp_path / f"g{len(kw)}.db"), f"sqlite:///{tmp_path / f's{uuid.uuid4().hex[:6]}.db'}",
                         str(REPO), agent_auth=True, hg_token=None, **kw)
        r = TestClient(app).post("/auth/hg-lots", json={"lo_b64": base64.b64encode(b"{}").decode(), "sig": "x" * 60},
                                 headers=OP)
        assert r.status_code == 503


def test_kho_van_hanh_thieu_bang_so_la_503_va_khong_cap(he, monkeypatch):
    import cfpq.lo_ky as lk
    monkeypatch.setattr(lk, "co_bang", lambda engine: False)
    c, k, d = he["c"], he["k"], he["d"]
    tok(c, "Lead SLT", "368", "6789")
    b = _lo(k, 1, cap=[{"agent": "Lead SLT", "sbt_id": "368", "branch": "6789", "scope": "write_noncanonical"}])
    r = _gui(c, b, _ky(d, k[0], b))
    assert r.status_code == 503 and "sql/40" in r.json()["detail"]
    assert issubclass(KhoLoChuaSan, lk.LoiLoKy)


def test_sql_40_trong_kho_la_ban_4_cua_6788_chi_them_quyet_dinh():
    q = sql_migration()
    goc = "/mnt/project-files/6788-lo-co-chu-ky-20261223-b4/sql/40-so-lo-ky.sql"
    if os.path.exists(goc):
        khac = [x for x in difflib.unified_diff(open(goc, encoding="utf-8").read().splitlines(), q.splitlines(), lineterm="", n=0)
                if x[:1] in "+-" and not x.startswith(("+++", "---"))]
        assert len(khac) == 3 and all("quyet_dinh" in x or x.startswith("-  lo_id") for x in khac), khac
    assert "GRANT DELETE" not in q and "GRANT TRUNCATE" not in q and "GRANT UPDATE (so_cuoi)" in q
    assert "ts DOUBLE PRECISION NOT NULL DEFAULT extract(epoch from clock_timestamp())" in q


@pytest.mark.skipif(not PG, reason="cần CFPQ_TEST_PG_URL")
def test_pg_migration_ap_duoc_hai_lan_chi_ghi_them_va_gio_csdl():
    import psycopg
    from sqlalchemy.engine import make_url
    from cfpq.lo_ky import migrate_lo_ky_pg
    raw = PG.replace("postgresql+psycopg://", "postgresql://")
    db = "t_" + uuid.uuid4().hex[:10]
    with psycopg.connect(raw, autocommit=True) as c:
        c.execute(f"CREATE DATABASE {db}")
        co_san = c.execute("SELECT 1 FROM pg_roles WHERE rolname='cfpq_sbt_app'").fetchone()
        if not co_san:
            c.execute("CREATE ROLE cfpq_sbt_app NOLOGIN")
    url = make_url(PG).set(database=db).render_as_string(hide_password=False)
    raw2 = url.replace("postgresql+psycopg://", "postgresql://")
    try:
        with psycopg.connect(raw2, autocommit=True) as c:
            c.execute("CREATE SCHEMA cfpq_sbt")
        migrate_lo_ky_pg(url)
        migrate_lo_ky_pg(url)                                                # chạy lại được
        r = "cfpq_sbt_app"
        with psycopg.connect(raw2, autocommit=True) as c:
            for t in ("hg_lo_da_nhan", "hg_lo_ket_qua", "hg_lenh_khoa_log", "hg_khoa_so_cuoi"):
                priv = {p: c.execute("SELECT has_table_privilege(%s, %s, %s)", (r, f"cfpq_sbt.{t}", p)).fetchone()[0]
                        for p in ("SELECT", "DELETE", "TRUNCATE")}
                assert priv == {"SELECT": True, "DELETE": False, "TRUNCATE": False}
                rls = c.execute("SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE oid = to_regclass(%s)",
                                (f"cfpq_sbt.{t}",)).fetchone()
                assert rls == (True, True)
            assert c.execute("SELECT has_column_privilege(%s, 'cfpq_sbt.hg_lenh_khoa_log', 'ts', 'INSERT')", (r,)).fetchone()[0] is False
            for t in ("hg_lo_da_nhan", "hg_lo_ket_qua", "hg_lenh_khoa_log"):
                assert c.execute("SELECT has_table_privilege(%s, %s, 'UPDATE')", (r, f"cfpq_sbt.{t}")).fetchone()[0] is False

        class _Kho:
            from sqlalchemy import create_engine
            engine = create_engine(url)
            clock = staticmethod(lambda: 0.0)
        assert abs(gio_kho(_Kho) - time.time()) < 2                          # PostgreSQL: giờ máy chủ CSDL, không đồng hồ kho
        _Kho.engine.dispose()
    finally:
        with psycopg.connect(raw, autocommit=True) as c:
            c.execute(f"DROP DATABASE IF EXISTS {db} WITH (FORCE)")
            if not co_san:
                c.execute("DROP ROLE IF EXISTS cfpq_sbt_app")


# ---------------- thu hồi khóa, thay khóa, phục hồi, chống phát lại xuyên Local và Cloud (HG 23/12 02:38Z) ----------------
CAP_WN = [{"agent": "Lead SLT", "sbt_id": "368", "branch": "6789", "scope": "write_noncanonical"}]


def test_lenh_khoa_qua_route_phuc_hoi_thu_hoi_khoa_va_quyen_them_khoa_moi(he):
    c, k, R, d = he["c"], he["k"], he["R"], he["d"]
    tok(c, "Lead SLT", "368", "6789")
    b1 = _lo(k, 1, cap=CAP_WN)
    assert _gui(c, b1, _ky(d, k[0], b1)).status_code == 200
    lead_ok = c.get("/auth/hg-lots/status", headers=OP).json()
    assert lead_ok["mo"] and lead_ok["khoa_ky_ghim"] == [k[2]] and lead_ok["khoa_phuc_hoi_ghim"] == [R[2]]
    assert lead_ok["can_CFPQ_HG_TOKEN"] is False and lead_ok["bo_qua_khong_ghim"] == 0
    kB = _khoa(d, "hg-b")
    lenh = _lenh(R, 1, thu_hoi=[k[2]], them=[kB[1]], thu_hoi_quyen=True)
    assert _gui(c, lenh, _ky(d, R[0], lenh)).status_code == 403                     # chữ ký lô (namespace lô) không làm lệnh khóa
    r = _gui_lenh(c, lenh, _ky(d, R[0], lenh, ns="cfp-hg-khoa@cfp.plus"))
    assert r.status_code == 200, r.text
    assert r.json()["vai"] == "phuc_hoi" and r.json()["da_thu_hoi_quyen"] == 1 and r.json()["da_them_khoa"] == [kB[2]]
    b2 = _lo(k, 2, cap=CAP_WN)
    assert _gui(c, b2, _ky(d, k[0], b2)).status_code == 403                        # A đã thu hồi dù còn trong biến
    b3 = _lo(kB, 1, cap=CAP_WN)
    assert _gui(c, b3, _ky(d, kB[0], b3)).status_code == 200                       # B (thêm bằng lệnh) dùng được, không đổi biến
    st = c.get("/auth/hg-lots/status", headers=OP).json()
    assert st["khoa_ky_ghim"] == [k[2]]                                            # danh sách ghim không đổi: thu hồi ở sổ chung


def test_lo_co_truong_thu_hoi_khoa_cu_bi_tu_choi(he):
    from cfpq.lo_ky import LoiLoKy, ap_lo_ky
    k, d = he["k"], he["d"]
    b = json.loads(_lo(k, 1, cap=CAP_WN)); b["thu_hoi_khoa"] = [k[2]]; b = json.dumps(b).encode()
    with pytest.raises(LoiLoKy, match="trường lạ"):
        ap_lo_ky(he["auth"], b, _ky(d, k[0], b), k[1], he["R"][1], MT)


def test_write_noncanonical_het_han_theo_lo_khong_theo_token(he):
    from cfpq.agent_auth import HgGrant
    c, k, d, auth = he["c"], he["k"], he["d"], he["auth"]
    tok(c, "Lead SLT", "368", "6789")
    now = time.time()
    b = json.loads(_lo(k, 1, cap=CAP_WN)); b.update(ky_luc=now, hieu_luc_den=now + 600, ttl_s=7 * 86400)
    b = json.dumps(b).encode()
    r = _gui(c, b, _ky(d, k[0], b))
    assert r.status_code == 200, r.text
    with auth.store._tx() as s:
        g = s.get(HgGrant, r.json()["grant_ids"][0])
        assert g.scope == "write_noncanonical" and g.expires <= now + 600 + 5      # trước đây: hạn token (mặc định dài hơn)
    cid = auth.principal(tok(c, "6789-SBT-1", "368", "6789").json()["token"]).credential_id
    from cfpq.agent_auth import AuthError
    with pytest.raises(AuthError, match="write_noncanonical"):
        auth._cap_noi_bo(cid, "write_noncanonical", "HG-X", ttl_s=8 * 86400)


def test_gioi_han_tan_suat_429_khong_audit_khong_kiem_chu_ky(he, monkeypatch):
    import cfpq.lo_ky as lk
    from cfpq.sbt.store import Audit
    c, k, d, auth = he["c"], he["k"], he["d"], he["auth"]
    gh = lk.gioi_han_cho(auth.store.engine)
    monkeypatch.setattr(gh, "toi_da", 3)
    b = _lo(k, 1, cap=CAP_WN)
    s = _ky(d, k[0], b)
    sua = b.replace(b"write_noncanonical", b"write_noncanonicaL")

    def dem():
        with auth.store._tx() as ss:
            return ss.query(Audit).filter(Audit.event == "HG_LO_KY_TU_CHOI").count()
    ma = [_gui(c, sua, s).status_code for _ in range(5)]
    assert ma == [403, 403, 403, 429, 429]
    assert dem() == 3 and gh.bi_chan == 2
    assert c.get("/auth/hg-lots/status", headers=OP).json()["tan_suat"]["bi_chan"] == 2
    monkeypatch.setenv("CFPQ_HG_LO_TOI_DA_PHUT", "0")
    with pytest.raises(lk.KhoLoChuaSan):
        lk.toi_da_phut()
    t = [0.0]
    g2 = lk.GioiHan(2, 60, mono=lambda: t[0])
    g2.lay(); g2.lay()
    with pytest.raises(lk.QuaTanSuat):
        g2.lay()
    t[0] = 61.0
    g2.lay()                                                                       # cửa sổ trượt


def test_khoa_bi_thu_hoi_trong_luc_lo_dang_cap_khong_lot_quyen(he, monkeypatch):
    """Lệnh khóa chạy giữa lúc lô đang cấp: bước chốt thấy khóa đã thu hồi → thu hồi quyền vừa cấp (nguyên mẫu để lọt)."""
    import cfpq.lo_ky as lk
    from cfpq.agent_auth import HgGrant
    c, k, R, d, auth = he["c"], he["k"], he["R"], he["d"], he["auth"]
    tok(c, "Lead SLT", "368", "6789")
    lenh = _lenh(R, 1, thu_hoi=[k[2]], thu_hoi_quyen=True)
    s_lenh = _ky(d, R[0], lenh, ns="cfp-hg-khoa@cfp.plus")
    goc = auth._cap_noi_bo

    def cap_roi_lenh_chen(*a, **kw):
        g = goc(*a, **kw)
        assert _gui_lenh(c, lenh, s_lenh).status_code == 200                       # Cloud thu hồi khóa A đúng lúc này
        return g
    monkeypatch.setattr(auth, "_cap_noi_bo", cap_roi_lenh_chen)
    b = _lo(k, 1, cap=CAP_WN)
    r = _gui(c, b, _ky(d, k[0], b))
    assert r.status_code == 403 and "thu hồi trong lúc lô đang cấp" in r.json()["detail"]
    with auth.store._tx() as ss:
        assert all(g.revoked for g in ss.query(HgGrant).all())


def test_quyet_dinh_de_xuat_bang_van_hanh_qua_tai_lieu_ky_khong_can_CFPQ_HG_TOKEN(he):
    from cfpq.ops.app import attach_ops
    app, c, k, d = he["app"], he["c"], he["k"], he["d"]
    attach_ops(app, "op-t0k", ":memory:", hg_token=None)
    ops = app.state.ops_store
    pid = ops.propose("thu-lo-ky", "Đề xuất thử", "Lý do thử", {"x": 1}, "LOW")["proposal_id"]
    now = time.time()

    def qd(so, de_xuat=pid, quyet_dinh="APPROVED", **kw):
        x = {"schema": "cfp-quyet-dinh/1", "lo_id": str(uuid.uuid4()), "moi_truong": MT, "khoa": k[2], "so_thu_tu": so,
             "ky_luc": now, "hieu_luc_den": now + 600, "ly_do": "Duyệt đề xuất thử", "de_xuat": de_xuat, "quyet_dinh": quyet_dinh}
        x.update(kw)
        return json.dumps(x, ensure_ascii=False).encode()
    duong = f"/ops/api/proposals/{pid}/decision-signed"
    assert c.post(f"/ops/api/proposals/{pid}/decision", json={"decision": "APPROVED", "hg_ref": "HG-X"},
                  headers={"X-HG-Token": "x"}).status_code == 503                 # cổng token cũ đóng
    b0 = qd(1, de_xuat="khac")
    assert _gui(c, b0, _ky(d, k[0], b0), duong=duong).status_code == 403           # ký cho đề xuất khác
    b1 = qd(2)
    s1 = _ky(d, k[0], b1)
    r = _gui(c, b1, s1, duong=duong)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "APPROVED" and r.json()["hg_ref"].startswith("LOKY-2-") and r.json()["applied"] is False
    assert _gui(c, b1, s1, duong=duong).status_code == 403                         # phát lại
    assert _gui(c, b1, s1).status_code == 403                                       # quyết định không dùng làm lô cấp quyền
    assert _gui(c, b1, s1, h={}, duong=duong).status_code in (401, 503)


def test_audit_khoi_dong_va_canh_bao_khi_doi_khoa_qua_create_app(tmp_path, monkeypatch):
    from cfpq.sbt.store import Audit
    d = str(tmp_path)
    kA, kB = _khoa(d, "hg-a"), _khoa(d, "hg-b")
    db = f"sqlite:///{tmp_path / 'sbt.db'}"
    _ghim(monkeypatch, {kA[2], kB[2]})

    def app(k):
        return create_app("op-t0k", ":memory:", db, str(REPO), agent_auth=True, hg_token=None, hg_khoa_cong_khai=k[1],
                          hg_moi_truong=MT)
    assert app(kA).state.hg_lo_ky["khoi_dong"] == "HG_KHOA_KHOI_DONG"
    assert app(kA).state.hg_lo_ky["khoi_dong"] == "HG_KHOA_KHOI_DONG"
    a3 = app(kB)
    assert a3.state.hg_lo_ky["khoi_dong"] == "HG_KHOA_THAY_DOI"
    assert a3.state.agent_auth.store.verify_audit()["ok"] is True


def test_app_from_env_chi_mo_cong_lo_ky_o_che_do_kho_ben(monkeypatch):
    import cfpq.api as api
    seen = {}
    monkeypatch.setattr(api, "create_app", lambda *a, **k: seen.update(k) or "app")
    for v in ("CFPQ_REQUIRE_PG", "CFPQ_GW3_DB", "CFPQ_SBT_DB", "CFPQ_DANH_MUC_ID", "CFPQ_TUYEN"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("CFPQ_HG_KHOA_CONG_KHAI", "ssh-ed25519 AAAA x")
    monkeypatch.setenv("CFPQ_HG_KHOA_PHUC_HOI", "ssh-ed25519 BBBB r")
    monkeypatch.setenv("CFPQ_HG_MOI_TRUONG", MT)
    api.app_from_env()
    assert seen["hg_khoa_cong_khai"] is None and seen["hg_khoa_phuc_hoi"] is None   # kho tạm / bộ nhớ: sổ không chung → đóng
    assert seen["hg_moi_truong"] is None
    u = "postgresql://h/d?sslmode=verify-full"
    monkeypatch.setenv("CFPQ_GW3_DB", u); monkeypatch.setenv("CFPQ_SBT_DB", u)
    api.app_from_env()
    assert seen["hg_khoa_cong_khai"] == "ssh-ed25519 AAAA x" and seen["hg_khoa_phuc_hoi"] == "ssh-ed25519 BBBB r"
    import cfpq.lo_ky as lk
    assert lk.HG_VAN_TAY_GHIM == frozenset() and lk.HG_VAN_TAY_PHUC_HOI_GHIM == frozenset()   # chưa có vân tay HG → đóng


@pytest.mark.skipif(not PG, reason="cần CFPQ_TEST_PG_URL")
def test_pg_hai_tuyen_local_cloud_cung_so_khong_phat_lai_va_thu_hoi_khoa_thay_ngay(tmp_path, monkeypatch):
    """Hai Backend (Local, Cloud) cùng kho SBT PostgreSQL: lô đã áp ở tuyến này bị tuyến kia từ chối; khóa thu hồi ở một tuyến
    bị tuyến kia từ chối ngay."""
    import psycopg
    from sqlalchemy.engine import make_url
    from cfpq.lo_ky import ap_lo_ky, doc_khoa_cong_khai
    raw = PG.replace("postgresql+psycopg://", "postgresql://")
    db = "t_" + uuid.uuid4().hex[:10]
    with psycopg.connect(raw, autocommit=True) as c:
        c.execute(f"CREATE DATABASE {db}")
    url = make_url(PG).set(database=db).render_as_string(hide_password=False)
    try:
        d = str(tmp_path)
        kA, kB, kR = _khoa(d, "hg-a"), _khoa(d, "hg-b"), _khoa(d, "hg-r")
        keys = kA[1] + "\n" + kB[1]
        _ghim(monkeypatch, {kA[2], kB[2]}, {kR[2]})

        def tuyen(ten):
            app = create_app("op-t0k", ":memory:", url, str(REPO), agent_auth=True, hg_token=None,
                             hg_khoa_cong_khai=keys, hg_moi_truong=MT, hg_khoa_phuc_hoi=kR[1])
            return TestClient(app)
        local = tuyen("local")
        sup = {b: [{"agent": f"{b}-SBT-{i}", "role": "hỗ trợ"} for i in range(2)] for b in LEADS}
        assert local.post("/sbt", json={"id": "368", "leads": LEADS}, headers={**OP, "X-CFP-Branch": "6789"}).status_code == 201
        assert local.put("/sbt/368/team", json={"support": sup}, headers={**OP, "X-CFP-Branch": "6788"}).status_code == 200
        tok(local, "Lead SLT", "368", "6789")
        cloud = tuyen("cloud")
        cap = [{"agent": "Lead SLT", "sbt_id": "368", "branch": "6789", "scope": "write_noncanonical"}]
        b1 = _lo(kA, 1, cap=cap); s1 = _ky(d, kA[0], b1)
        assert _gui(local, b1, s1).status_code == 200
        assert _gui(cloud, b1, s1).status_code == 403             # cùng lô gửi sang tuyến kia: phát lại
        b0 = _lo(kA, 1, cap=cap)                                 # lô mới nhưng số thứ tự cũ
        assert _gui(cloud, b0, _ky(d, kA[0], b0)).status_code == 403
        bR = _lenh(kR, 1, thu_hoi=[kA[2]])
        assert _gui_lenh(cloud, bR, _ky(d, kR[0], bR, ns="cfp-hg-khoa@cfp.plus")).status_code == 200
        b2 = _lo(kA, 2, cap=cap)
        r = _gui(local, b2, _ky(d, kA[0], b2))
        assert r.status_code == 403 and "không nằm trong danh sách" in r.json()["detail"]   # A rời tập khóa hiệu lực ngay
        bB = _lo(kB, 1, cap=cap)
        assert _gui(local, bB, _ky(d, kB[0], bB)).status_code == 200
        assert doc_khoa_cong_khai(keys)                          # danh sách khóa không đổi: thu hồi nằm ở sổ dùng chung
        del ap_lo_ky
    finally:
        with psycopg.connect(raw, autocommit=True) as c:
            c.execute(f"DROP DATABASE IF EXISTS {db} WITH (FORCE)")


def test_ghi_thang_khoa_vao_nhat_ky_khong_cap_duoc_quyen_qua_route(he):
    """87783 (Lô 26 bản 15411a4 KHÔNG ĐẠT): ghi thẳng khóa vào CSDL làm máy chủ cấp quyền. Bản 4: tập khóa chỉ tính từ chuỗi lệnh ký
    nối về khóa ghim; dòng ghi thẳng (ký bằng khóa lạ) bị bỏ qua, cổng vẫn từ chối, trạng thái báo dòng không hợp lệ."""
    import hashlib
    from sqlalchemy import insert
    import cfpq.lo_ky as lk
    from cfpq.agent_auth import HgGrant
    c, k, d, auth = he["c"], he["k"], he["d"], he["auth"]
    tok(c, "Lead SLT", "368", "6789")
    X = _khoa(d, "ke-gian")
    gia = _lenh(k, 9, thu_hoi=[k[2]], them=[X[1]]).replace(k[2].encode(), X[2].encode())
    with auth.store.engine.begin() as cc:
        cc.execute(insert(lk.LOG_KHOA).values(lo_id=str(uuid.uuid4()), khoa_ky=X[2], so_thu_tu=9,
                                              lenh_b64=base64.b64encode(gia).decode(),
                                              chu_ky=_ky(d, X[0], gia, ns="cfp-hg-khoa@cfp.plus"),
                                              sha256=hashlib.sha256(gia).hexdigest(), ts=time.time()))
    bX = _lo(k, 1, cap=CAP_WN).replace(k[2].encode(), X[2].encode())
    r = _gui(c, bX, _ky(d, X[0], bX))
    assert r.status_code == 403 and "không nằm trong danh sách" in r.json()["detail"]
    with auth.store._tx() as s:
        assert s.query(HgGrant).count() == 0
    st = c.get("/auth/hg-lots/status", headers=OP).json()
    assert st["nhat_ky_dong_khong_hop_le"] == 1 and st["khoa_ky_hieu_luc"] == [k[2]]
    bA = _lo(k, 1, cap=CAP_WN)
    assert _gui(c, bA, _ky(d, k[0], bA)).status_code == 200                       # khóa thật vẫn dùng được


def test_dau_noi_bo_lo_ky_khong_di_qua_http(he):
    from cfpq.agent_auth import DA_XAC_MINH_LO_KY, AuthError
    c, auth = he["c"], he["auth"]
    cid = auth.principal(tok(c, "Lead SLT", "368", "6789").json()["token"]).credential_id
    assert c.post("/auth/hg-grants", json={"credential_id": cid, "scope": "write_noncanonical", "hg_ref": "HG-X"},
                  headers={"X-HG-Token": str(DA_XAC_MINH_LO_KY)}).status_code == 503       # header là chuỗi: không bao giờ là dấu
    with pytest.raises(AuthError, match="chưa cấu hình"):
        auth.hg_grant(str(DA_XAC_MINH_LO_KY), cid, "write_noncanonical", "HG-X")
    g = auth.hg_grant(DA_XAC_MINH_LO_KY, cid, "write_noncanonical", "LOKY-THU", ttl_s=60)
    assert g["expires"] <= time.time() + 61
