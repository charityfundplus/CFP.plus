"""Bản chép bộ ca của 6788 bản 4 (6788-lo-co-chu-ky-20261223-b4/kiem-thu/test_lo_ky.py, sha256 b594e2cf…) chạy với mã TRONG KHO
(cfpq.lo_ky). Chỉ đổi đường import và thư mục kho mặc định; không đổi ca nào, không đổi khẳng định nào. Ca T5, U2 đọc sql/40
của kho (= bản 4 của 6788 + loai quyet_dinh).
6788 • Bộ kiểm lô có chữ ký (bản 4) (anh chọn 23/12/2026 02:19Z). Chữ ký tạo bằng ssh-keygen thật (OpenSSH 9.6, cùng lệnh công cụ ký của anh).
Phần K1–K13, K15–K16: kho SBT thử SQLite (helper kiểm thử của kho; ID 368/3680 là dữ liệu thử). K14: PostgreSQL 16 cục bộ dùng một lần.
Biến: CFPQ_REPO (sandbox/6789-quant-lab), LC_PG_SOCK, LC_PG_PORT. Không chạm Supabase thật, Render."""
from __future__ import annotations

import base64
import json
import multiprocessing as mp
import os
import subprocess
import sys
import time
import uuid

import pytest

REPO = os.environ.get("CFPQ_REPO") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, REPO)
sys.path.insert(0, REPO)
import cfpq.lo_ky as LK  # noqa: E402
from cfpq.lo_ky import (NAMESPACE, NS_KHOA, LoiLoKy, ap_lenh_khoa, ap_lo_ky, doc_khoa_cong_khai, ghi_audit_khoi_dong,  # noqa: E402
                   khoa_tu_bien, nhan_lo, nhan_so, tao_bang, van_tay)
from cfpq.agent_auth import HgGrant  # noqa: E402
from cfpq.sbt.store import Audit  # noqa: E402
from tests.test_p3_agent_auth import bearer, hg_mission, mk, tok  # noqa: E402

MT = "cfp-sandbox-gmnsmggqvbwlgluvscfh"
# 87783 (BAO_CAO_87783_lo26b_ed0727a.md): máy không có ssh-keygen (OpenSSH ≥ 8.1) thì bỏ qua cả tệp, không báo đỏ. Thêm ở bản trong kho.
import shutil  # noqa: E402
pytestmark = pytest.mark.skipif(not shutil.which("ssh-keygen"), reason="cần ssh-keygen (OpenSSH ≥ 8.1) để tạo chữ ký thật")


def _tao_khoa(d, ten):
    f = os.path.join(d, ten)
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", ten, "-f", f], check=True)
    pub = open(f + ".pub").read().strip()
    return f, pub, van_tay(base64.b64decode(pub.split()[1]))


def _ky(d, khoa_f, b: bytes, ns=NAMESPACE) -> str:
    f = os.path.join(d, f"lo-{uuid.uuid4().hex[:8]}.json")
    open(f, "wb").write(b)
    subprocess.run(["ssh-keygen", "-q", "-Y", "sign", "-f", khoa_f, "-n", ns, f], check=True, capture_output=True)
    return open(f + ".sig").read()


@pytest.fixture
def he(tmp_path, monkeypatch):
    os.chdir(REPO)
    _, c = mk(tmp_path, hg="hg-s3cret")
    auth = c.app.state.agent_auth
    lead = bearer(tok(c, "Lead SLT", "368", "6789").json())
    m = hg_mission(c, lead, "368", "Nhiệm vụ thử lô ký", hg="hg-s3cret").json()["mission_key"]
    tok(c, "6789-SBT-0", "368", "6789")
    tok(c, "6788-SBT-0", "3680", "6788")
    auth.hg_token = None                                  # bỏ CFPQ_HG_TOKEN khỏi máy chủ từ đây
    tao_bang(auth.store.engine)
    kA = _tao_khoa(str(tmp_path), "hg-a")
    kB = _tao_khoa(str(tmp_path), "hg-b")
    kR = _tao_khoa(str(tmp_path), "hg-phuc-hoi")
    monkeypatch.setattr(LK, "HG_VAN_TAY_GHIM", frozenset({kA[2]}))          # ghim trong mã (bản 3: hàm áp tự lọc)
    monkeypatch.setattr(LK, "HG_VAN_TAY_PHUC_HOI_GHIM", frozenset({kR[2]}))
    return {"c": c, "auth": auth, "m": m, "A": kA, "B": kB, "R": kR, "d": str(tmp_path), "mp": monkeypatch,
            "khoa": kA[1], "phuc_hoi": kR[1]}


def _lo(h, so=1, k="A", **kw):
    now = time.time()
    d = {"schema": "cfp-lo-ky/1", "lo_id": str(uuid.uuid4()), "moi_truong": MT, "khoa": h[k][2], "so_thu_tu": so,
         "ky_luc": now, "hieu_luc_den": now + 86400, "ttl_s": 86400, "ly_do": "Lô thử",
         "cap": [{"agent": "6789-SBT-0", "sbt_id": "368", "branch": "6789", "scope": "execute_approved", "role": "executor",
                  "mission_key": h["m"]},
                 {"agent": "6788-SBT-0", "sbt_id": "3680", "branch": "6788", "scope": "execute_approved", "role": "reviewer",
                  "mission_key": h["m"]}]}
    d.update(kw)
    return json.dumps(d, ensure_ascii=False, indent=1).encode()


def _so_quyen(auth):
    with auth.store._tx() as s:
        return len([g for g in s.query(HgGrant).all() if not g.revoked and g.scope == "execute_approved"])


def _ap(h, b, sig, khoa=None, ghim=None):
    if ghim is not None:
        h["mp"].setattr(LK, "HG_VAN_TAY_GHIM", frozenset(ghim))
    return ap_lo_ky(h["auth"], b, sig, h["khoa"] if khoa is None else khoa, h["phuc_hoi"], MT)


def test_K1_lo_ky_hop_le_cap_dung_quyen_va_ssh_keygen_cung_xac_minh(he):
    b = _lo(he)
    sig = _ky(he["d"], he["A"][0], b)
    r = _ap(he, b, sig)
    assert r["da_cap"] == 2 and _so_quyen(he["auth"]) == 2 and r["khoa"] == he["A"][2]
    f = os.path.join(he["d"], "x.json")
    open(f, "wb").write(b)
    open(f + ".sig", "w").write(sig)
    open(os.path.join(he["d"], "signers"), "w").write(f"hg {he['A'][1]}\n")
    v = subprocess.run(["ssh-keygen", "-Y", "verify", "-f", os.path.join(he["d"], "signers"), "-I", "hg", "-n", NAMESPACE,
                        "-s", f + ".sig"], stdin=open(f, "rb"), capture_output=True)
    assert v.returncode == 0                                 # cùng định dạng với công cụ chuẩn


def test_K2_sua_mot_byte_bi_tu_choi(he):
    b = _lo(he)
    sig = _ky(he["d"], he["A"][0], b)
    with pytest.raises(LoiLoKy, match="không khớp nội dung"):
        _ap(he, b.replace(b'"ttl_s": 86400', b'"ttl_s": 86401'), sig)
    assert _so_quyen(he["auth"]) == 0


def test_K3_khoa_la_khong_co_trong_danh_sach(he):
    b = _lo(he, k="B")
    with pytest.raises(LoiLoKy, match="không nằm trong danh sách"):
        _ap(he, b, _ky(he["d"], he["B"][0], b))
    assert _so_quyen(he["auth"]) == 0


def test_K4_chu_ky_cho_muc_dich_khac_bi_tu_choi(he):
    b = _lo(he)
    with pytest.raises(LoiLoKy, match="namespace"):
        _ap(he, b, _ky(he["d"], he["A"][0], b, ns="file"))


def test_K5_chong_phat_lai(he):
    b1 = _lo(he, so=5)
    s1 = _ky(he["d"], he["A"][0], b1)
    _ap(he, b1, s1)
    with pytest.raises(LoiLoKy, match="phát lại"):
        _ap(he, b1, s1)                                       # đúng lô cũ
    for so in (5, 4):
        b = _lo(he, so=so)
        with pytest.raises(LoiLoKy, match="phát lại hoặc lô cũ"):
            _ap(he, b, _ky(he["d"], he["A"][0], b))           # lô mới nhưng số thứ tự không tăng
    b6 = _lo(he, so=6, cap=[], thu_hoi=[])
    with pytest.raises(LoiLoKy, match="cần cap hoặc thu_hoi"):
        _ap(he, b6, _ky(he["d"], he["A"][0], b6))
    assert _so_quyen(he["auth"]) == 2


@pytest.mark.parametrize("sua,loi", [
    (lambda n: {"ky_luc": n - 8 * 86400, "hieu_luc_den": n - 3600}, "hết hạn"),
    (lambda n: {"ky_luc": n + 3600, "hieu_luc_den": n + 7200}, "tương lai"),
    (lambda n: {"ky_luc": n, "hieu_luc_den": n + 8 * 86400}, "7 ngày"),
    (lambda n: {"ttl_s": 8 * 86400}, "ttl_s"),
])
def test_K6_kiem_thoi_han(he, sua, loi):
    b = _lo(he, **sua(time.time()))
    with pytest.raises(LoiLoKy, match=loi):
        _ap(he, b, _ky(he["d"], he["A"][0], b))
    assert _so_quyen(he["auth"]) == 0


def test_K7_lo_ky_cho_moi_truong_khac(he):
    b = _lo(he, moi_truong="cfp-production")
    with pytest.raises(LoiLoKy, match="môi trường"):
        _ap(he, b, _ky(he["d"], he["A"][0], b))


@pytest.mark.parametrize("cap,loi", [
    ({"scope": "admin"}, "ngoài phạm vi"),
    ({"scope": "read"}, "ngoài phạm vi"),
    ({"role": ""}, "role và mission_key"),
    ({"extra": 1}, "sai trường"),
])
def test_K8_kiem_pham_vi(he, cap, loi):
    m = {"agent": "6789-SBT-0", "sbt_id": "368", "branch": "6789", "scope": "execute_approved", "role": "executor",
         "mission_key": he["m"], **cap}
    b = _lo(he, cap=[m])
    with pytest.raises(LoiLoKy, match=loi):
        _ap(he, b, _ky(he["d"], he["A"][0], b))


def test_K9_khong_con_CFPQ_HG_TOKEN_cong_cu_dong_lo_ky_van_chay(he):
    c, auth = he["c"], he["auth"]
    cid = auth.principal(tok(c, "6789-SBT-1", "368", "6789").json()["token"]).credential_id
    r = c.post("/auth/hg-grants", json={"credential_id": cid, "scope": "execute_approved", "hg_ref": "HG-X", "role": "executor",
                                        "mission_key": he["m"]}, headers={"X-HG-Token": "hg-s3cret"})
    assert r.status_code == 503                               # cổng token cũ đóng hẳn
    b = _lo(he)
    assert _ap(he, b, _ky(he["d"], he["A"][0], b))["da_cap"] == 2
    assert auth.hg_token is None                              # không để lại khóa nào trên đối tượng thật


def test_K10_loi_giua_lo_thu_hoi_va_tieu_so(he):
    bad = {"agent": "6789-SBT-0", "sbt_id": "368", "branch": "6789", "scope": "execute_approved", "role": "reviewer",
           "mission_key": he["m"]}                            # người kiểm cùng SBT nhiệm vụ → hg_grant từ chối ở mục 3
    b = _lo(he, so=3, cap=json.loads(_lo(he))["cap"] + [bad])
    s = _ky(he["d"], he["A"][0], b)
    with pytest.raises(LoiLoKy, match="Đã thu hồi 2"):
        _ap(he, b, s)
    assert _so_quyen(he["auth"]) == 0
    with pytest.raises(LoiLoKy, match="phát lại"):
        _ap(he, b, s)                                         # không áp lại được lô lỗi; anh ký lô mới số lớn hơn


def test_K11_hai_khoa_va_go_khoa(he):
    hai = he["A"][1] + "\n" + he["B"][1] + "\nrac khong hop le\nssh-rsa AAAAB3 x"
    assert set(khoa_tu_bien(hai, {he["A"][2], he["B"][2]})) == {he["A"][2], he["B"][2]}
    bA, bB = _lo(he, so=1, k="A"), _lo(he, so=1, k="B")      # số thứ tự tính riêng từng khóa
    sA, sB = _ky(he["d"], he["A"][0], bA), _ky(he["d"], he["B"][0], bB)
    _ap(he, bA, sA, khoa=hai, ghim={he["A"][2], he["B"][2]})
    with pytest.raises(LoiLoKy, match="không nằm trong danh sách"):
        _ap(he, bB, sB, khoa=he["A"][1])                       # khóa B bị gỡ khỏi biến môi trường
    with pytest.raises(LoiLoKy, match="đóng"):
        _ap(he, bB, sB, khoa="")


def test_K12_truong_khoa_khong_khop_khoa_da_ky(he):
    b = _lo(he, k="B")                                        # ghi vân tay B nhưng ký bằng A
    with pytest.raises(LoiLoKy, match="không khớp khóa đã ký"):
        _ap(he, b, _ky(he["d"], he["A"][0], b), khoa=he["A"][1] + "\n" + he["B"][1], ghim={he["A"][2], he["B"][2]})


def test_K13_thu_hoi_qua_lo_ky(he):
    b1 = _lo(he, so=1)
    _ap(he, b1, _ky(he["d"], he["A"][0], b1))
    with he["auth"].store._tx() as s:
        gids = [g.grant_id for g in s.query(HgGrant).all() if not g.revoked and g.scope == "execute_approved"]
    b2 = _lo(he, so=2, cap=[], thu_hoi=gids)
    assert _ap(he, b2, _ky(he["d"], he["A"][0], b2))["da_thu_hoi"] == 2
    assert _so_quyen(he["auth"]) == 0


def test_K15_chu_ky_bi_sua_va_rac(he):
    b = _lo(he)
    sig = _ky(he["d"], he["A"][0], b)
    lines = sig.strip().splitlines()
    raw = bytearray(base64.b64decode("".join(lines[1:-1])))
    raw[-5] ^= 1
    hong = lines[0] + "\n" + base64.b64encode(bytes(raw)).decode() + "\n" + lines[-1]
    for s in (hong, "", "-----BEGIN SSH SIGNATURE-----\nAAAA\n-----END SSH SIGNATURE-----", "xin chao"):
        with pytest.raises(LoiLoKy):
            _ap(he, b, s)
    assert _so_quyen(he["auth"]) == 0


def test_K16_audit_moi_lan_nhan_hay_tu_choi_va_chuoi_nguyen(he):
    b = _lo(he)
    s = _ky(he["d"], he["A"][0], b)
    with pytest.raises(LoiLoKy):
        _ap(he, b, s, khoa="")
    _ap(he, b, s)
    with he["auth"].store._tx() as ss:
        ev = [a.event for a in ss.query(Audit).order_by(Audit.seq).all() if a.event.startswith("HG_LO_KY")]
    assert ev == ["HG_LO_KY_TU_CHOI", "HG_LO_KY_DA_AP"]
    assert he["auth"].store.verify_audit()["ok"] is True


# ---------------- K14: hai tiến trình tranh nhận cùng một lô trên PostgreSQL ----------------
SOCK, PORT = os.environ.get("LC_PG_SOCK"), os.environ.get("LC_PG_PORT")
URL = f"postgresql+psycopg://pgadmin@/postgres?host={SOCK}&port={PORT}"
SCH = "cfpq_lo_ky_thu"


def _tranh(lo_id, so, n, q):
    sys.path.insert(0, REPO)
    from sqlalchemy import create_engine
    from cfpq.lo_ky import LoiLoKy as L, nhan_so as ns
    e = create_engine(URL, connect_args={"options": f"-csearch_path={SCH}"})
    ok = 0
    for _ in range(n):
        try:
            ns(e, lo_id, "SHA256:khoa-thu", so, "0" * 64)
            ok += 1
        except L:
            pass
    e.dispose()
    q.put(ok)


@pytest.mark.skipif(not SOCK, reason="cần PostgreSQL cục bộ")
def test_K14_PG_hai_tien_trinh_cung_mot_lo_chi_mot_lan_nhan():
    from sqlalchemy import create_engine, text
    e = create_engine(URL)
    with e.begin() as c:
        c.execute(text(f"DROP SCHEMA IF EXISTS {SCH} CASCADE"))
        c.execute(text(f"CREATE SCHEMA {SCH}"))
    e2 = create_engine(URL, connect_args={"options": f"-csearch_path={SCH}"})
    tao_bang(e2)
    e2.dispose()
    ctx = mp.get_context("spawn")
    q = ctx.Queue()
    lo = str(uuid.uuid4())
    ps = [ctx.Process(target=_tranh, args=(lo, 7, 10, q)) for _ in range(2)]
    for p in ps:
        p.start()
    tong = sum(q.get(timeout=120) for _ in ps)
    for p in ps:
        p.join(30)
    ps = [ctx.Process(target=_tranh, args=(str(uuid.uuid4()), 7, 1, q)) for _ in range(2)]   # lô khác, cùng số 7
    for p in ps:
        p.start()
    them = sum(q.get(timeout=120) for _ in ps)
    for p in ps:
        p.join(30)
    with e.begin() as c:
        n = c.execute(text(f"SELECT count(*) FROM {SCH}.hg_lo_da_nhan")).scalar()
        c.execute(text(f"DROP SCHEMA {SCH} CASCADE"))
    e.dispose()
    assert tong == 1 and them == 0 and n == 1



# ---------------- Sửa theo 87783 (P1–P5) ----------------
@pytest.mark.parametrize("ly_do", ["Lô thử\x1b[8m ẩn", "Lô \u202e đảo chiều", "Lô\u2028xuống dòng", "Lô\u200b"])
def test_P1_ky_tu_dieu_khien_hoac_an_bi_tu_choi(he, ly_do):
    b = _lo(he, ly_do=ly_do)
    with pytest.raises(LoiLoKy, match="ký tự điều khiển hoặc ẩn"):
        _ap(he, b, _ky(he["d"], he["A"][0], b))
    assert _so_quyen(he["auth"]) == 0


@pytest.mark.parametrize("sua", [
    lambda b: b.replace(b'"cap":', b'"cap": [], "cap":', 1),
    lambda b: b.replace(b'"ttl_s": 86400', b'"ttl_s": NaN', 1),
    lambda b: b"\xef\xbb\xbf" + b,
])
def test_P2_json_khoa_lap_nan_bom_bi_tu_choi(he, sua):
    b = sua(_lo(he))
    with pytest.raises(LoiLoKy, match="khóa lặp|không hợp lệ|BOM|JSON"):
        _ap(he, b, _ky(he["d"], he["A"][0], b))
    assert _so_quyen(he["auth"]) == 0


def test_P3_ghim_van_tay_ke_sua_bien_khong_them_duoc_khoa(he):
    bien = he["A"][1] + "\n" + he["B"][1]                    # kẻ sửa biến môi trường thêm khóa B của mình
    # mã chỉ ghim A (fixture)
    b = _lo(he, k="B")
    with pytest.raises(LoiLoKy, match="không nằm trong danh sách"):
        _ap(he, b, _ky(he["d"], he["B"][0], b), khoa=bien)
    with pytest.raises(LoiLoKy, match="đóng"):
        _ap(he, b, _ky(he["d"], he["B"][0], b), khoa=bien, ghim=frozenset())


def test_P4_audit_khoi_dong_canh_bao_khi_doi_khoa(he):
    a = he["auth"]
    assert ghi_audit_khoi_dong(a, he["khoa"], he["phuc_hoi"], MT)["su_kien"] == "HG_KHOA_KHOI_DONG"
    assert ghi_audit_khoi_dong(a, he["khoa"], he["phuc_hoi"], MT)["su_kien"] == "HG_KHOA_KHOI_DONG"
    r = ghi_audit_khoi_dong(a, he["B"][1], he["phuc_hoi"], MT)   # B không được ghim → tập khóa ký đổi
    assert r["su_kien"] == "HG_KHOA_THAY_DOI" and r["truoc"]["ky"] == [he["A"][2]]
    assert a.store.verify_audit()["ok"] is True


def test_P5_han_quyen_khong_vuot_han_lo(he):
    now = time.time()
    b = _lo(he, ky_luc=now, hieu_luc_den=now + 3600, ttl_s=7 * 86400)
    _ap(he, b, _ky(he["d"], he["A"][0], b))
    with he["auth"].store._tx() as s:
        het = [g.expires for g in s.query(HgGrant).all() if not g.revoked and g.scope == "execute_approved"]
    assert len(het) == 2 and all(e <= now + 3600 + 5 for e in het)


# ---------------- Lệnh khóa: thay, thu hồi, phục hồi (R1–R7) ----------------
def _lenh(h, k, so=1, **kw):
    now = time.time()
    d = {"schema": "cfp-lenh-khoa/1", "lo_id": str(uuid.uuid4()), "moi_truong": MT, "khoa": h[k][2], "so_thu_tu": so,
         "ky_luc": now, "hieu_luc_den": now + 3600, "ly_do": "Lệnh khóa thử", "thu_hoi": [], "them": [], "thu_hoi_quyen": False}
    d.update(kw)
    return json.dumps(d, ensure_ascii=False, indent=1).encode()


def _ak(h, b, sig, khoa=None):
    return ap_lenh_khoa(h["auth"].store.engine, b, sig, h["khoa"] if khoa is None else khoa, h["phuc_hoi"], MT, auth=h["auth"])


def test_R1_khoa_tu_thay_bang_khoa_moi(he):
    b = _lenh(he, "A", thu_hoi=[he["A"][2]], them=[he["B"][1]])
    r = _ak(he, b, _ky(he["d"], he["A"][0], b, ns=NS_KHOA))
    assert r["vai"] == "ky" and r["da_thu_hoi_khoa"] == [he["A"][2]] and r["da_them_khoa"] == [he["B"][2]]
    bA = _lo(he, k="A", so=1)
    with pytest.raises(LoiLoKy, match="không nằm trong danh sách"):
        _ap(he, bA, _ky(he["d"], he["A"][0], bA))             # A đã thu hồi dù vẫn ghim trong biến
    bB = _lo(he, k="B", so=1)
    assert _ap(he, bB, _ky(he["d"], he["B"][0], bB))["khoa"] == he["B"][2]   # B dùng được, không cần đổi biến


@pytest.mark.parametrize("kw", [
    lambda h: {"them": [h["B"][1]]},                                   # thêm khóa mà không tự thu hồi
    lambda h: {"thu_hoi": [h["A"][2]], "them": [h["B"][1], h["R"][1]]},  # thêm hai khóa
    lambda h: {"thu_hoi": [h["B"][2]]},                                # thu hồi khóa khác
])
def test_R2_khoa_bi_lay_cap_khong_giu_minh_song_va_them_khoa(he, kw):
    b = _lenh(he, "A", **kw(he))
    with pytest.raises(LoiLoKy):
        _ak(he, b, _ky(he["d"], he["A"][0], b, ns=NS_KHOA))
    bA = _lo(he, k="A")
    assert _ap(he, bA, _ky(he["d"], he["A"][0], bA))["da_cap"] == 2    # A vẫn nguyên, không có khóa lạ


def test_R3_khoa_phuc_hoi_thu_hoi_khoa_mat_va_quyen_da_cap(he):
    b1 = _lo(he, so=1)
    _ap(he, b1, _ky(he["d"], he["A"][0], b1))
    assert _so_quyen(he["auth"]) == 2
    b = _lenh(he, "R", thu_hoi=[he["A"][2]], them=[he["B"][1]], thu_hoi_quyen=True)
    r = _ak(he, b, _ky(he["d"], he["R"][0], b, ns=NS_KHOA))
    assert r["vai"] == "phuc_hoi" and r["da_thu_hoi_quyen"] == 2 and _so_quyen(he["auth"]) == 0
    bB = _lo(he, k="B")
    assert _ap(he, bB, _ky(he["d"], he["B"][0], bB))["da_cap"] == 2


def test_R4_khoa_phuc_hoi_khong_ky_duoc_lo_cap_quyen_va_khong_bi_lenh_dong_cham(he):
    b = _lo(he, k="R")
    with pytest.raises(LoiLoKy, match="không nằm trong danh sách"):
        _ap(he, b, _ky(he["d"], he["R"][0], b))
    b2 = _lenh(he, "R", thu_hoi=[he["R"][2]])
    with pytest.raises(LoiLoKy, match="khóa phục hồi"):
        _ak(he, b2, _ky(he["d"], he["R"][0], b2, ns=NS_KHOA))


def test_R5_chu_ky_lo_khong_dung_lam_lenh_khoa_va_nguoc_lai(he):
    b = _lenh(he, "A", thu_hoi=[he["A"][2]])
    with pytest.raises(LoiLoKy, match="namespace"):
        _ak(he, b, _ky(he["d"], he["A"][0], b, ns=NAMESPACE))
    bl = _lo(he)
    with pytest.raises(LoiLoKy, match="namespace"):
        _ap(he, bl, _ky(he["d"], he["A"][0], bl, ns=NS_KHOA))


def test_R6_khoa_da_thu_hoi_khong_them_lai(he):
    b = _lenh(he, "R", so=1, thu_hoi=[he["A"][2]], them=[he["B"][1]])
    _ak(he, b, _ky(he["d"], he["R"][0], b, ns=NS_KHOA))
    b2 = _lenh(he, "R", so=2, them=[he["A"][1]])
    with pytest.raises(LoiLoKy, match="không thêm lại"):
        _ak(he, b2, _ky(he["d"], he["R"][0], b2, ns=NS_KHOA))


def test_R7_phat_lai_lenh_khoa(he):
    b = _lenh(he, "R", so=4, thu_hoi=[he["B"][2]])
    s = _ky(he["d"], he["R"][0], b, ns=NS_KHOA)
    _ak(he, b, s)
    with pytest.raises(LoiLoKy, match="phát lại"):
        _ak(he, b, s)
    b2 = _lenh(he, "R", so=3, thu_hoi=[he["B"][2]])
    with pytest.raises(LoiLoKy, match="phát lại hoặc lô cũ"):
        _ak(he, b2, _ky(he["d"], he["R"][0], b2, ns=NS_KHOA))


# ---------------- X: Local + Cloud trên một kho PostgreSQL, đồng hồ máy lệch ----------------
SCH2 = "cfpq_lo_ky_x"
URL2 = f"postgresql+psycopg://pgadmin@/postgres?host={SOCK}&port={PORT}"


def _tien_trinh(viec, lech, args, ghim, q):
    import time as _t
    goc = _t.time
    _t.time = lambda: goc() + lech                               # giả lập máy lệch giờ
    sys.path.insert(0, REPO)
    from sqlalchemy import create_engine
    import cfpq.lo_ky as L
    L.HG_VAN_TAY_GHIM, L.HG_VAN_TAY_PHUC_HOI_GHIM = frozenset(ghim[0]), frozenset(ghim[1])
    e = create_engine(URL2, connect_args={"options": f"-csearch_path={SCH2}"})
    try:
        if viec == "lenh":
            L.ap_lenh_khoa(e, *args)
        else:
            L.nhan_lo(e, *args)
        q.put("OK")
    except L.LoiLoKy as x:
        q.put("LOI: " + str(x))
    finally:
        e.dispose()


def _chay(viec, lech, args, ghim):
    ctx = mp.get_context("spawn")
    q = ctx.Queue()
    p = ctx.Process(target=_tien_trinh, args=(viec, lech, args, ghim, q))
    p.start()
    r = q.get(timeout=120)
    p.join(30)
    return r


@pytest.mark.skipif(not SOCK, reason="cần PostgreSQL cục bộ")
def test_X1_PG_thu_hoi_o_Cloud_co_hieu_luc_ngay_o_Local_va_han_theo_gio_CSDL(tmp_path):
    from sqlalchemy import create_engine, text
    e = create_engine(URL2)
    with e.begin() as c:
        c.execute(text(f"DROP SCHEMA IF EXISTS {SCH2} CASCADE"))
        c.execute(text(f"CREATE SCHEMA {SCH2}"))
    e2 = create_engine(URL2, connect_args={"options": f"-csearch_path={SCH2}"})
    tao_bang(e2)
    with e2.begin() as c:                                    # bản 4: giờ chèn do CSDL ghi (sql/40 có thêm trigger)
        c.execute(text("ALTER TABLE hg_lenh_khoa_log ALTER COLUMN ts SET DEFAULT extract(epoch from clock_timestamp())"))
    e2.dispose()
    d = str(tmp_path)
    A, R = _tao_khoa(d, "a"), _tao_khoa(d, "r")
    env, ph, g = A[1], R[1], ({A[2]}, {R[2]})
    h = {"A": A, "R": R, "m": "M-THU"}
    lo1 = _lo(h, so=1, cap=[{"agent": "x", "sbt_id": "368", "branch": "6789", "scope": "write_noncanonical"}])
    # Local có đồng hồ máy nhanh 8 ngày: nếu dùng giờ máy, lô hợp lệ bị coi là hết hạn. Giờ CSDL → nhận.
    assert _chay("lo", 8 * 86400, (lo1, _ky(d, A[0], lo1), env, ph, MT), g) == "OK"
    # Cloud (đồng hồ chậm 2 ngày) dùng khóa phục hồi thu hồi A
    lenh = _lenh(h, "R", thu_hoi=[A[2]])
    assert _chay("lenh", -2 * 86400, (lenh, _ky(d, R[0], lenh, ns=NS_KHOA), env, ph, MT), g) == "OK"
    # Local áp lô mới của A ngay sau đó: bị chặn, dù biến môi trường ở Local vẫn còn A
    lo2 = _lo(h, so=2, cap=[{"agent": "x", "sbt_id": "368", "branch": "6789", "scope": "write_noncanonical"}])
    r = _chay("lo", 8 * 86400, (lo2, _ky(d, A[0], lo2), env, ph, MT), g)
    # Lô đã hết hạn theo giờ CSDL bị chặn dù máy Local chậm 30 ngày
    now = time.time()
    lo3 = _lo(h, so=3, ky_luc=now - 2 * 86400, hieu_luc_den=now - 86400,
              cap=[{"agent": "x", "sbt_id": "368", "branch": "6789", "scope": "write_noncanonical"}])
    A2 = _tao_khoa(d, "a2")
    lo3 = lo3.replace(A[2].encode(), A2[2].encode())
    r3 = _chay("lo", -30 * 86400, (lo3, _ky(d, A2[0], lo3), A2[1], "", MT), ({A2[2]}, set()))
    with e.begin() as c:
        so = c.execute(text(f"SELECT so_cuoi FROM {SCH2}.hg_khoa_so_cuoi WHERE khoa=:k"), {"k": A[2]}).scalar()
        c.execute(text(f"DROP SCHEMA {SCH2} CASCADE"))
    e.dispose()
    assert r.startswith("LOI") and ("không nằm trong danh sách" in r or "đóng" in r)   # A là khóa duy nhất: tập khóa rỗng, đóng
    assert "hết hạn" in r3 and so == 2147483647



# ---------------- Bản 3: mọi khóa phải truy về vân tay ghim qua chuỗi lệnh có chữ ký (T1–T5) ----------------
def _ghi_thang(h, lenh: bytes, chu_ky: str, khoa_ky="SHA256:gia", so=1, lo_id=None):
    """Kẻ có quyền ghi CSDL chèn thẳng một dòng vào nhật ký lệnh khóa, không qua hàm áp."""
    import hashlib
    from sqlalchemy import insert
    d = json.loads(lenh) if lenh.strip().startswith(b"{") else {}
    with h["auth"].store.engine.begin() as c:
        c.execute(insert(LK.LOG_KHOA).values(lo_id=lo_id or d.get("lo_id") or str(uuid.uuid4()), khoa_ky=khoa_ky, so_thu_tu=so,
                                             lenh_b64=base64.b64encode(lenh).decode(), chu_ky=chu_ky,
                                             sha256=hashlib.sha256(lenh).hexdigest(), ts=time.time()))


def test_T1_ca_Q1_cua_87783_chen_thang_khoa_la_khong_qua(he):
    C = _tao_khoa(he["d"], "ke-gian")
    # (a) dòng không chữ ký hợp lệ; (b) lệnh tự ký bằng khóa lạ C "thêm C"
    _ghi_thang(he, json.dumps({"them": [C[1]]}).encode(), "-----BEGIN SSH SIGNATURE-----\nAAAA\n-----END SSH SIGNATURE-----")
    lc = _lenh(he, "B", thu_hoi=[], them=[C[1]])
    lc = lc.replace(he["B"][2].encode(), C[2].encode())
    _ghi_thang(he, lc, _ky(he["d"], C[0], lc, ns=NS_KHOA), khoa_ky=C[2])
    b = _lo(he, k="A").replace(he["A"][2].encode(), C[2].encode())
    with pytest.raises(LoiLoKy, match="không nằm trong danh sách"):
        _ap(he, b, _ky(he["d"], C[0], b))
    assert _so_quyen(he["auth"]) == 0
    r = ghi_audit_khoi_dong(he["auth"], he["khoa"], he["phuc_hoi"], MT)
    assert r["hien"]["ky"] == [he["A"][2]] and len(r["canh_bao"]) == 2      # hai dòng giả bị phát hiện


def test_T2_khoa_da_thu_hoi_bi_lay_cap_chen_thang_lenh_cung_khong_qua(he):
    b = _lenh(he, "R", thu_hoi=[he["A"][2]])
    _ak(he, b, _ky(he["d"], he["R"][0], b, ns=NS_KHOA))                 # anh thu hồi A bằng khóa phục hồi
    C = _tao_khoa(he["d"], "ke-gian")
    lx = _lenh(he, "A", so=9, thu_hoi=[he["A"][2]], them=[C[1]])       # kẻ giữ A tự ký "A thay bằng C", ghi thẳng vào nhật ký
    _ghi_thang(he, lx, _ky(he["d"], he["A"][0], lx, ns=NS_KHOA), khoa_ky=he["A"][2], so=9)
    with pytest.raises(LoiLoKy, match="không nằm trong danh sách|đã bị thu hồi"):
        _ak(he, lx, _ky(he["d"], he["A"][0], lx, ns=NS_KHOA))            # qua hàm áp cũng bị chặn
    bc = _lo(he, k="A").replace(he["A"][2].encode(), C[2].encode())
    with pytest.raises(LoiLoKy):
        _ap(he, bc, _ky(he["d"], C[0], bc))
    with he["auth"].store.engine.connect() as c:
        hl, thu, cb = LK.tap_khoa(c, khoa_tu_bien(he["khoa"], LK.HG_VAN_TAY_GHIM), khoa_tu_bien(he["phuc_hoi"], LK.HG_VAN_TAY_PHUC_HOI_GHIM), MT)
    assert C[2] not in hl and he["A"][2] in thu and len(cb) == 1


def test_T3_sua_mot_byte_lenh_trong_nhat_ky_thi_khoa_them_mat_hieu_luc(he):
    b = _lenh(he, "R", them=[he["B"][1]])
    _ak(he, b, _ky(he["d"], he["R"][0], b, ns=NS_KHOA))
    C = _tao_khoa(he["d"], "ke-gian")
    from sqlalchemy import update
    gia = b.replace(he["B"][1].split()[1].encode(), C[1].split()[1].encode())
    with he["auth"].store.engine.begin() as c:                          # SQLite không có trigger: giả lập kẻ có quyền UPDATE
        c.execute(update(LK.LOG_KHOA).values(lenh_b64=base64.b64encode(gia).decode(),
                                             sha256=__import__("hashlib").sha256(gia).hexdigest()))
    bc = _lo(he, k="A").replace(he["A"][2].encode(), C[2].encode())
    with pytest.raises(LoiLoKy, match="không nằm trong danh sách"):
        _ap(he, bc, _ky(he["d"], C[0], bc))
    bb = _lo(he, k="B").replace(b'"so_thu_tu": 1', b'"so_thu_tu": 1')
    with pytest.raises(LoiLoKy, match="không nằm trong danh sách"):
        _ap(he, bb, _ky(he["d"], he["B"][0], bb))                        # cả B cũng mất: dòng bị sửa bị bỏ qua


def test_T4_chuoi_nhieu_buoc_noi_ve_khoa_ghim(he):
    C = _tao_khoa(he["d"], "c")
    b1 = _lenh(he, "R", so=1, thu_hoi=[he["A"][2]], them=[he["B"][1]])   # phục hồi: A → B
    _ak(he, b1, _ky(he["d"], he["R"][0], b1, ns=NS_KHOA))
    b2 = _lenh(he, "B", so=1, thu_hoi=[he["B"][2]], them=[C[1]])         # B (không ghim, có chuỗi) tự thay sang C
    assert _ak(he, b2, _ky(he["d"], he["B"][0], b2, ns=NS_KHOA))["da_them_khoa"] == [C[2]]
    bc = _lo(he, k="A").replace(he["A"][2].encode(), C[2].encode())
    assert _ap(he, bc, _ky(he["d"], C[0], bc))["da_cap"] == 2


def _sql_40():
    return open(os.path.join(HERE, "..", "sql", "40-so-lo-ky.sql"), encoding="utf-8").read()


@pytest.mark.skipif(not SOCK, reason="cần PostgreSQL cục bộ")
def test_T5_PG_sql_40_role_van_hanh_chi_ghi_them_va_van_chay_du_luong(tmp_path, monkeypatch):
    import secrets as _s
    import psycopg
    from sqlalchemy import create_engine, insert, text
    own = f"postgresql://pgadmin@/postgres?host={SOCK}&port={PORT}"
    pw = _s.token_urlsafe(18)
    with psycopg.connect(own, autocommit=True) as c:
        c.execute(_sql_40())
        c.execute(psycopg.sql.SQL("ALTER ROLE cfpq_sbt_app LOGIN PASSWORD {}").format(psycopg.sql.Literal(pw)))
    app = create_engine(f"postgresql+psycopg://cfpq_sbt_app:{pw}@/postgres?host={SOCK}&port={PORT}",
                        connect_args={"options": "-csearch_path=cfpq_sbt"})
    try:
        d = str(tmp_path)
        A, B, R, C = (_tao_khoa(d, x) for x in ("a", "b", "r", "c"))
        monkeypatch.setattr(LK, "HG_VAN_TAY_GHIM", frozenset({A[2]}))
        monkeypatch.setattr(LK, "HG_VAN_TAY_PHUC_HOI_GHIM", frozenset({R[2]}))
        h = {"A": A, "B": B, "R": R, "m": "M"}
        cap = [{"agent": "x", "sbt_id": "368", "branch": "6789", "scope": "write_noncanonical"}]
        # Đủ luồng dưới quyền tối thiểu: nhận lô, thay khóa A → B, nhận lô của B
        lo1 = _lo(h, so=1, cap=cap)
        nhan_lo(app, lo1, _ky(d, A[0], lo1), A[1], R[1], MT)
        l1 = _lenh(h, "A", so=2, thu_hoi=[A[2]], them=[B[1]])
        ap_lenh_khoa(app, l1, _ky(d, A[0], l1, ns=NS_KHOA), A[1], R[1], MT)
        lo2 = _lo(h, k="B", so=1, cap=cap)
        nhan_lo(app, lo2, _ky(d, B[0], lo2), A[1], R[1], MT)
        # Role vận hành không sửa, xóa, cắt bảng chỉ ghi thêm; không hạ số cuối; không đổi tên khóa
        bi_chan = []
        for sql in ("UPDATE hg_lenh_khoa_log SET khoa_ky='x'", "DELETE FROM hg_lenh_khoa_log", "TRUNCATE hg_lenh_khoa_log",
                    "UPDATE hg_lo_da_nhan SET so_thu_tu=99", "DELETE FROM hg_lo_da_nhan", "DELETE FROM hg_lo_ket_qua",
                    f"UPDATE hg_khoa_so_cuoi SET so_cuoi=0 WHERE khoa='{A[2]}'", "UPDATE hg_khoa_so_cuoi SET khoa='x'",
                    "DELETE FROM hg_khoa_so_cuoi", "ALTER TABLE hg_lenh_khoa_log DISABLE TRIGGER ALL"):
            try:
                with app.begin() as c:
                    c.execute(text(sql))
                bi_chan.append(False)
            except Exception:
                bi_chan.append(True)
        # Owner cũng bị trigger chặn sửa nhật ký
        with psycopg.connect(own) as c:
            try:
                c.execute("UPDATE cfpq_sbt.hg_lenh_khoa_log SET khoa_ky='x'")
                owner_chan = False
            except Exception:
                owner_chan = True
        # Role vận hành CHÈN được dòng giả (INSERT có quyền), nhưng dòng giả không thành khóa
        lg = _lenh(h, "B", so=7, thu_hoi=[], them=[C[1]]).replace(B[2].encode(), C[2].encode())
        with app.begin() as c:
            c.execute(insert(LK.LOG_KHOA).values(lo_id=str(uuid.uuid4()), khoa_ky=C[2], so_thu_tu=7,
                                                 lenh_b64=base64.b64encode(lg).decode(), chu_ky=_ky(d, C[0], lg, ns=NS_KHOA),
                                                 sha256=__import__("hashlib").sha256(lg).hexdigest()))
        lo3 = _lo(h, k="A", so=1, cap=cap).replace(A[2].encode(), C[2].encode())
        with pytest.raises(LoiLoKy, match="không nằm trong danh sách"):
            nhan_lo(app, lo3, _ky(d, C[0], lo3), A[1], R[1], MT)
        lo4 = _lo(h, so=5, cap=cap)
        with pytest.raises(LoiLoKy):
            nhan_lo(app, lo4, _ky(d, A[0], lo4), A[1], R[1], MT)          # A đã tự thay sang B
        assert all(bi_chan), bi_chan
        assert owner_chan
    finally:
        app.dispose()
        with psycopg.connect(own, autocommit=True) as c:
            c.execute("ALTER ROLE cfpq_sbt_app NOLOGIN PASSWORD NULL")
            c.execute("DROP TABLE IF EXISTS cfpq_sbt.hg_lo_ket_qua, cfpq_sbt.hg_lo_da_nhan, cfpq_sbt.hg_lenh_khoa_log, "
                      "cfpq_sbt.hg_khoa_so_cuoi")
            c.execute("DROP FUNCTION IF EXISTS cfpq_sbt.hg_chi_ghi_them(), cfpq_sbt.hg_so_chi_tang(), cfpq_sbt.hg_lenh_gio_chen()")



# ---------------- Bản 4: lệnh hết hạn chèn thẳng vào nhật ký không có hiệu lực (U1–U2) ----------------
def test_U1_lenh_da_ky_nhung_het_han_chen_thang_bi_bo_qua(he):
    now = time.time()
    cu = _lenh(he, "R", so=1, them=[he["B"][1]], ky_luc=now - 3 * 86400, hieu_luc_den=now - 2 * 86400)
    sig = _ky(he["d"], he["R"][0], cu, ns=NS_KHOA)                     # lệnh thật anh từng ký, chưa từng gửi, đã hết hạn
    with pytest.raises(LoiLoKy, match="hết hạn"):
        _ak(he, cu, sig)                                                 # qua hàm áp: bị chặn như cũ
    _ghi_thang(he, cu, sig, khoa_ky=he["R"][2], so=1)                    # chèn thẳng, giờ chèn = bây giờ
    bb = _lo(he, k="B")
    with pytest.raises(LoiLoKy, match="không nằm trong danh sách"):
        _ap(he, bb, _ky(he["d"], he["B"][0], bb))
    with he["auth"].store.engine.connect() as c:
        hl, _, cb = LK.tap_khoa(c, khoa_tu_bien(he["khoa"], LK.HG_VAN_TAY_GHIM),
                                khoa_tu_bien(he["phuc_hoi"], LK.HG_VAN_TAY_PHUC_HOI_GHIM), MT)
    assert he["B"][2] not in hl and any("ngoài thời hạn" in x for _, x in cb)


@pytest.mark.skipif(not SOCK, reason="cần PostgreSQL cục bộ")
def test_U2_PG_CSDL_tu_ghi_gio_chen_va_tu_choi_lenh_het_han(tmp_path):
    import hashlib
    import secrets as _s
    import psycopg
    from sqlalchemy import create_engine, insert, text
    own = f"postgresql://pgadmin@/postgres?host={SOCK}&port={PORT}"
    pw = _s.token_urlsafe(18)
    with psycopg.connect(own, autocommit=True) as c:
        c.execute(_sql_40())
        c.execute(psycopg.sql.SQL("ALTER ROLE cfpq_sbt_app LOGIN PASSWORD {}").format(psycopg.sql.Literal(pw)))
    app = create_engine(f"postgresql+psycopg://cfpq_sbt_app:{pw}@/postgres?host={SOCK}&port={PORT}",
                        connect_args={"options": "-csearch_path=cfpq_sbt"})
    try:
        d = str(tmp_path)
        R, B = _tao_khoa(d, "r"), _tao_khoa(d, "b")
        h = {"R": R, "B": B}
        now = time.time()

        def dong(lenh, **kw):
            return dict(lo_id=json.loads(lenh)["lo_id"], khoa_ky=R[2], so_thu_tu=json.loads(lenh)["so_thu_tu"],
                        lenh_b64=base64.b64encode(lenh).decode(), chu_ky=_ky(d, R[0], lenh, ns=NS_KHOA),
                        sha256=hashlib.sha256(lenh).hexdigest(), **kw)
        het = _lenh(h, "R", so=1, them=[B[1]], ky_luc=now - 3 * 86400, hieu_luc_den=now - 2 * 86400)
        con = _lenh(h, "R", so=2, them=[B[1]], ky_luc=now - 60, hieu_luc_den=now + 3600)
        kq = {}
        for ten, eng, v in (("het_han_app", app, dong(het)), ("ts_app", app, dong(con, ts=now - 86400)),
                            ("het_han_owner_ts_lui", None, dong(het, ts=now - 2.5 * 86400))):
            try:
                if eng is None:
                    with psycopg.connect(own) as c:
                        c.execute("INSERT INTO cfpq_sbt.hg_lenh_khoa_log(lo_id,khoa_ky,so_thu_tu,lenh_b64,chu_ky,sha256,ts) "
                                  "VALUES (%(lo_id)s,%(khoa_ky)s,%(so_thu_tu)s,%(lenh_b64)s,%(chu_ky)s,%(sha256)s,%(ts)s)", v)
                else:
                    with eng.begin() as c:
                        c.execute(insert(LK.LOG_KHOA).values(**v))
                kq[ten] = "VAO"
            except Exception:
                kq[ten] = "CHAN"
        with psycopg.connect(own) as c:                                  # owner chèn lệnh còn hạn kèm giờ lùi: giờ bị đè thành bây giờ
            v = dong(con, ts=now - 86400)
            c.execute("INSERT INTO cfpq_sbt.hg_lenh_khoa_log(lo_id,khoa_ky,so_thu_tu,lenh_b64,chu_ky,sha256,ts) "
                      "VALUES (%(lo_id)s,%(khoa_ky)s,%(so_thu_tu)s,%(lenh_b64)s,%(chu_ky)s,%(sha256)s,%(ts)s)", v)
            ts = c.execute("SELECT ts FROM cfpq_sbt.hg_lenh_khoa_log WHERE lo_id=%s", (v["lo_id"],)).fetchone()[0]
        assert kq == {"het_han_app": "CHAN", "ts_app": "CHAN", "het_han_owner_ts_lui": "CHAN"}, kq
        assert abs(ts - time.time()) < 60
    finally:
        app.dispose()
        with psycopg.connect(own, autocommit=True) as c:
            c.execute("ALTER ROLE cfpq_sbt_app NOLOGIN PASSWORD NULL")
            c.execute("DROP TABLE IF EXISTS cfpq_sbt.hg_lo_ket_qua, cfpq_sbt.hg_lo_da_nhan, cfpq_sbt.hg_lenh_khoa_log, "
                      "cfpq_sbt.hg_khoa_so_cuoi")
            c.execute("DROP FUNCTION IF EXISTS cfpq_sbt.hg_chi_ghi_them(), cfpq_sbt.hg_so_chi_tang(), cfpq_sbt.hg_lenh_gio_chen()")


# ---------------- Bản 4: hai lỗi 6789 tìm khi tích hợp bản 2 (Lô 26) (V1–V2) ----------------
def test_V1_lenh_thu_hoi_khoa_chay_dung_luc_lo_dang_cap_khong_lot_quyen(he, monkeypatch):
    """Chen lệnh 'khóa phục hồi thu hồi A, thu luôn quyền' vào giữa: sau khi lô của A đã cấp xong, trước khi lô chốt."""
    from cfpq.agent_auth import AgentAuth
    goc = AgentAuth.hg_grant
    dem = {"n": 0}
    lenh = _lenh(he, "R", thu_hoi=[he["A"][2]], thu_hoi_quyen=True)
    sig = _ky(he["d"], he["R"][0], lenh, ns=NS_KHOA)

    def cap_roi_chen_lenh(self, *a, **kw):
        g = goc(self, *a, **kw)
        dem["n"] += 1
        if dem["n"] == 2:                                                # quyền thứ hai vừa cấp → lệnh thu hồi chạy ngay
            _ak(he, lenh, sig)
        return g
    monkeypatch.setattr(AgentAuth, "hg_grant", cap_roi_chen_lenh)
    b = _lo(he)
    with pytest.raises(LoiLoKy, match="thu hồi trong lúc lô đang cấp"):
        _ap(he, b, _ky(he["d"], he["A"][0], b))
    assert dem["n"] == 2 and _so_quyen(he["auth"]) == 0               # không lọt quyền nào


@pytest.mark.skipif(not SOCK, reason="cần PostgreSQL cục bộ")
def test_V2_kho_SBT_tren_PG_ap_lo_va_lenh_khoa_khong_hong_o_audit(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine, text
    from cfpq.api import create_app
    from tests.test_p3_agent_auth import LEADS, OP
    sch = "cfpq_lo_ky_v2"
    own = create_engine(f"postgresql+psycopg://pgadmin@/postgres?host={SOCK}&port={PORT}")
    with own.begin() as c:
        c.execute(text(f"DROP SCHEMA IF EXISTS {sch} CASCADE"))
        c.execute(text(f"CREATE SCHEMA {sch}"))
    url = f"postgresql+psycopg://pgadmin@/postgres?host={SOCK}&port={PORT}&options=-csearch_path%3D{sch}"
    try:
        os.chdir(REPO)
        app = create_app("op-t0k", str(tmp_path / "gw3.db"), url, REPO, agent_auth=True, hg_token="hg-s3cret")
        c = TestClient(app)
        sup = {b: [{"agent": f"{b}-SBT-{k}", "role": "hỗ trợ"} for k in range(2)] for b in LEADS}
        for i in ("368", "3680"):
            assert c.post("/sbt", json={"id": i, "leads": LEADS}, headers={**OP, "X-CFP-Branch": "6789"}).status_code == 201
            assert c.put(f"/sbt/{i}/team", json={"support": sup}, headers={**OP, "X-CFP-Branch": "6788"}).status_code == 200
        auth = app.state.agent_auth
        assert auth.store.engine.dialect.name == "postgresql"
        lead = bearer(tok(c, "Lead SLT", "368", "6789").json())
        m = hg_mission(c, lead, "368", "Nhiệm vụ thử PG", hg="hg-s3cret").json()["mission_key"]
        tok(c, "6789-SBT-0", "368", "6789")
        tok(c, "6788-SBT-0", "3680", "6788")
        auth.hg_token = None
        tao_bang(auth.store.engine)
        with auth.store.engine.begin() as cc:
            cc.execute(text("ALTER TABLE hg_lenh_khoa_log ALTER COLUMN ts SET DEFAULT extract(epoch from clock_timestamp())"))
        d = str(tmp_path)
        A, R = _tao_khoa(d, "a"), _tao_khoa(d, "r")
        monkeypatch.setattr(LK, "HG_VAN_TAY_GHIM", frozenset({A[2]}))
        monkeypatch.setattr(LK, "HG_VAN_TAY_PHUC_HOI_GHIM", frozenset({R[2]}))
        h = {"A": A, "R": R, "m": m}
        b = _lo(h)
        assert ap_lo_ky(auth, b, _ky(d, A[0], b), A[1], R[1], MT)["da_cap"] == 2
        with pytest.raises(LoiLoKy):
            ap_lo_ky(auth, b, _ky(d, A[0], b), A[1], R[1], MT)             # phát lại: ghi audit từ chối trên PostgreSQL
        lenh = _lenh(h, "R", thu_hoi=[A[2]], thu_hoi_quyen=True)
        r = ap_lenh_khoa(auth.store.engine, lenh, _ky(d, R[0], lenh, ns=NS_KHOA), A[1], R[1], MT, auth=auth)
        assert r["da_thu_hoi_quyen"] == 2
        assert ghi_audit_khoi_dong(auth, A[1], R[1], MT)["hien"]["ky"] == []
        assert auth.store.verify_audit()["ok"] is True
        auth.store.engine.dispose()
    finally:
        with own.begin() as c:
            c.execute(text(f"DROP SCHEMA IF EXISTS {sch} CASCADE"))
        own.dispose()
