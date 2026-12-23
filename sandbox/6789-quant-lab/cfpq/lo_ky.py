"""Lô có chữ ký cho quyền Human Governance (Lô 26, 23/12/2026). Định dạng cfp-lo-ky/1, cfp-lenh-khoa/1 do 6788 chốt; theo bản 4.

Anh chọn 23/12/2026 02:19Z: "Chọn phương án LÔ CÓ CHỮ KÝ … Khóa ký riêng thuộc Human Governance. Máy chủ chỉ giữ khóa công khai
để xác minh. Chống giả mạo, chống phát lại và kiểm soát thời hạn, phạm vi quyền." 02:38Z: "Bổ sung thu hồi khóa, thay thế khóa,
phục hồi và chống phát lại xuyên Local và Cloud."

Nguồn: 6788-lo-co-chu-ky-20261223-b4 (SHA256SUMS 77e1f9de…; đặc tả mục 1–9, nguyên mẫu may-chu/lo_ky.py bản 4). Chép từ nguyên mẫu:
SSHSIG, ghim vân tay trong mã (hàm áp nhận biến môi trường THÔ và tự lọc), JSON chặt, nhật ký lệnh khóa có chữ ký là nguồn duy nhất
của tập khóa (tap_khoa chạy lại từ khóa ghim, dòng sai bị bỏ qua và cảnh báo), sổ lô và kết quả chỉ ghi thêm, số thứ tự so-sánh-và-đặt,
lệnh khóa tuần tự qua hàng "#lenh-khoa", chốt lô dưới khóa hàng, giờ CSDL, audit khởi động. Khác nguyên mẫu (phần của 6789):
* cấp quyền qua AgentAuth.hg_grant với dấu nội bộ DA_XAC_MINH_LO_KY (chỉ đối tượng Python trong tiến trình, không đi qua HTTP), đi thẳng
  vào luật có sẵn (_cap_noi_bo): không bản sao đối tượng, không khóa tạm, không cần CFPQ_HG_TOKEN;
* gói cryptography nhập lúc dùng; thiếu gói, khóa, môi trường, bảng sổ → KhoLoChuaSan (503), vẫn audit, không cấp, không tiêu số;
* giới hạn tần suất (mặc định 20 lần / 60 giây cho mỗi kho trong một tiến trình, CFPQ_HG_LO_TOI_DA_PHUT): vượt → 429, không kiểm
  chữ ký, không ghi audit; giới hạn kích thước lô 64 KiB, chữ ký 8 KiB;
* lô cfp-lo-ky/1 có trường lạ ở mức gốc bị từ chối (đặc tả mục 2);
* tài liệu ký cfp-quyet-dinh/1 cho quyết định đề xuất của bảng vận hành (cfpq/ops), thay X-HG-Token; loai "quyet_dinh" trong sổ;
* migration sql/40-so-lo-ky.sql trong kho = bản 4 của 6788 + loai 'quyet_dinh' trong CHECK. Chỉ soạn, CHƯA áp.
"""
from __future__ import annotations

import base64
import collections
import hashlib
import json
import os
import pathlib
import struct
import threading
import time
import unicodedata
import weakref

from sqlalchemy import Column, Float, Integer, MetaData, String, Table, Text, insert, inspect, select, text, update
from sqlalchemy.exc import IntegrityError

NAMESPACE = "cfp-hg-lo@cfp.plus"
NS_KHOA = "cfp-hg-khoa@cfp.plus"
SCHEMA_KHOA = "cfp-lenh-khoa/1"
SO_TOI_DA = 2147483647
HG_VAN_TAY_GHIM: frozenset[str] = frozenset()            # anh cung cấp sau khi tạo khóa ký; đổi = đổi mã, 87783 kiểm. Rỗng = đóng.
HG_VAN_TAY_PHUC_HOI_GHIM: frozenset[str] = frozenset()   # khóa phục hồi ghim; rỗng = không có đường phục hồi trong mã
KHOA_LENH = "#lenh-khoa"
SCHEMA = "cfp-lo-ky/1"
TOI_DA_S = 7 * 86400.0
LECH_CHO_PHEP_S = 300.0
HG_SCOPES = ("execute_approved", "write_noncanonical", "verify_evidence", "revoke_evidence")   # = cfpq.agent_auth.HG_SCOPES (có ca kiểm)


SCHEMA_QUYET_DINH = "cfp-quyet-dinh/1"
LO_TOI_DA_BYTE = 64 * 1024
CHU_KY_TOI_DA_BYTE = 8 * 1024
TAN_SUAT_MAC_DINH = 20                    # lần gọi / 60 giây / kho / tiến trình


class LoiLoKy(ValueError):
    """Bị từ chối (403), có ghi audit."""


class KhoLoChuaSan(LoiLoKy):
    """Cổng lô ký chưa sẵn sàng (503): thiếu khóa, môi trường, bảng sổ hoặc gói cryptography. Vẫn audit; không cấp, không tiêu số."""


class QuaTanSuat(LoiLoKy):
    """Gọi quá tần suất (429). Không kiểm chữ ký, không ghi audit."""


# ---------------- SSHSIG ----------------
def _doc(buf: bytes, i: int) -> tuple[bytes, int]:
    if i + 4 > len(buf):
        raise LoiLoKy("chữ ký hỏng (thiếu độ dài)")
    n = struct.unpack(">I", buf[i:i + 4])[0]
    if i + 4 + n > len(buf):
        raise LoiLoKy("chữ ký hỏng (độ dài sai)")
    return buf[i + 4:i + 4 + n], i + 4 + n


def _s(b: bytes) -> bytes:
    return struct.pack(">I", len(b)) + b


def _khoa_ed25519(blob: bytes) -> bytes:
    kieu, i = _doc(blob, 0)
    k, i = _doc(blob, i)
    if kieu != b"ssh-ed25519" or len(k) != 32 or i != len(blob):
        raise LoiLoKy("chỉ chấp nhận khóa ssh-ed25519")
    return k


def van_tay(blob: bytes) -> str:
    return "SHA256:" + base64.b64encode(hashlib.sha256(blob).digest()).decode().rstrip("=")


def doc_khoa_cong_khai(gia_tri: str | None) -> dict[str, bytes]:
    """Trả {vân tay: blob}. Dòng sai dạng hoặc không phải ed25519 bị bỏ qua; danh sách rỗng = đóng."""
    out = {}
    for dong in (gia_tri or "").splitlines():
        p = dong.strip().split()
        if len(p) >= 2 and p[0] == "ssh-ed25519":
            try:
                blob = base64.b64decode(p[1], validate=True)
                _khoa_ed25519(blob)
            except Exception:
                continue
            out[van_tay(blob)] = blob
    return out


def khoa_tu_bien(gia_tri: str | None, ghim: frozenset[str] | set[str]) -> dict[str, bytes]:
    """87783 điểm 5: chỉ giữ khóa có vân tay được ghim trong mã. Ghim rỗng → rỗng → đóng."""
    return {k: v for k, v in doc_khoa_cong_khai(gia_tri).items() if k in ghim}


def kiem_chu_ky(du_lieu: bytes, chu_ky_armor: str, khoa: dict[str, bytes], namespace: str = NAMESPACE) -> str:
    """Kiểm SSHSIG trên đúng du_lieu. Trả vân tay khóa đã ký. Mọi sai lệch → LoiLoKy."""
    dong = [x.strip() for x in chu_ky_armor.strip().splitlines()]
    if len(dong) < 3 or dong[0] != "-----BEGIN SSH SIGNATURE-----" or dong[-1] != "-----END SSH SIGNATURE-----":
        raise LoiLoKy("chữ ký không đúng định dạng SSH SIGNATURE")
    try:
        blob = base64.b64decode("".join(dong[1:-1]), validate=True)
    except Exception as e:
        raise LoiLoKy("chữ ký không đọc được") from e
    if blob[:6] != b"SSHSIG" or struct.unpack(">I", blob[6:10])[0] != 1:
        raise LoiLoKy("chữ ký không phải SSHSIG phiên bản 1")
    pk, i = _doc(blob, 10)
    ns, i = _doc(blob, i)
    res, i = _doc(blob, i)
    ha, i = _doc(blob, i)
    sig, i = _doc(blob, i)
    if i != len(blob):
        raise LoiLoKy("chữ ký có dữ liệu thừa")
    vt = van_tay(pk)
    if vt not in khoa or khoa[vt] != pk:
        raise LoiLoKy(f"khóa ký {vt} không nằm trong danh sách khóa công khai của Human Governance")
    if ns.decode("utf-8", "replace") != namespace:
        raise LoiLoKy(f"chữ ký cho mục đích khác (namespace {ns!r}), không phải {namespace}")
    if ha not in (b"sha512", b"sha256"):
        raise LoiLoKy("thuật toán băm không được chấp nhận")
    kieu, j = _doc(sig, 0)
    raw, j = _doc(sig, j)
    if kieu != b"ssh-ed25519" or len(raw) != 64 or j != len(sig):
        raise LoiLoKy("chữ ký không phải ed25519")
    h = hashlib.sha512(du_lieu).digest() if ha == b"sha512" else hashlib.sha256(du_lieu).digest()
    ky_tren = b"SSHSIG" + _s(ns) + _s(res) + _s(ha) + _s(h)
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except ImportError as e:                       # máy chưa có gói: cổng lô ký đóng (503), không đoán
        raise KhoLoChuaSan("máy chủ thiếu gói cryptography để kiểm chữ ký Ed25519 — đóng") from e
    try:
        Ed25519PublicKey.from_public_bytes(_khoa_ed25519(pk)).verify(raw, ky_tren)
    except InvalidSignature as e:
        raise LoiLoKy("chữ ký không khớp nội dung lô (lô bị sửa hoặc ký bằng khóa khác)") from e
    return vt




# ---------------- Sổ dùng chung (Local + Cloud trên một kho bền) ----------------
md = MetaData()
SO_LO = Table("hg_lo_da_nhan", md, Column("lo_id", String(64), primary_key=True), Column("loai", String(16), nullable=False),
              Column("khoa", String(80), nullable=False), Column("so_thu_tu", Integer, nullable=False),
              Column("sha256", String(64), nullable=False), Column("ts", Float, nullable=False))
KET_QUA = Table("hg_lo_ket_qua", md, Column("id", Integer, primary_key=True, autoincrement=True), Column("lo_id", String(64), nullable=False),
                Column("ket_qua", Text, nullable=False), Column("grant_ids", Text, nullable=False), Column("ts", Float, nullable=False))
DAU_KHOA = Table("hg_khoa_so_cuoi", md, Column("khoa", String(80), primary_key=True), Column("so_cuoi", Integer, nullable=False))
LOG_KHOA = Table("hg_lenh_khoa_log", md, Column("id", Integer, primary_key=True, autoincrement=True),
                 Column("lo_id", String(64), nullable=False, unique=True), Column("khoa_ky", String(80), nullable=False),
                 Column("so_thu_tu", Integer, nullable=False), Column("lenh_b64", Text, nullable=False),
                 Column("chu_ky", Text, nullable=False), Column("sha256", String(64), nullable=False),
                 Column("ts", Float, nullable=False))    # PostgreSQL: giờ chèn do CSDL ghi (sql/40), không do Gateway gửi


def tao_bang(engine) -> None:
    """Chỉ cho môi trường thử không có trigger (SQLite). PostgreSQL: dùng sql/40-so-lo-ky.sql (migration owner, anh duyệt).
    PostgreSQL có quyền DDL (kho thử): đặt DEFAULT giờ CSDL cho hg_lenh_khoa_log.ts như sql/40 (không có trigger)."""
    md.create_all(engine)
    if engine.dialect.name == "postgresql":
        with engine.begin() as c:
            c.execute(text("ALTER TABLE hg_lenh_khoa_log ALTER COLUMN ts SET DEFAULT extract(epoch from clock_timestamp())"))


BANG = ("hg_khoa_so_cuoi", "hg_lo_da_nhan", "hg_lo_ket_qua", "hg_lenh_khoa_log")


def co_bang(engine) -> bool:
    """Đủ bốn bảng bản 4. Bảng sổ bản cũ (hg_lo_da_nhan còn cột ket_qua) tính là chưa sẵn sàng."""
    ins = inspect(engine)
    if not set(BANG) <= set(ins.get_table_names()):
        return False
    cot = {c["name"] for c in ins.get_columns("hg_lo_da_nhan")}
    return {"lo_id", "loai", "khoa", "so_thu_tu", "sha256", "ts"} <= cot and "ket_qua" not in cot


def _san_sang(engine, moi_truong: str) -> None:
    if not moi_truong:
        raise KhoLoChuaSan("máy chủ chưa đặt CFPQ_HG_MOI_TRUONG — đóng")
    if not co_bang(engine):
        raise KhoLoChuaSan("chưa có bảng sổ lô ký bản 4 (hg_lo_da_nhan, hg_lo_ket_qua, hg_khoa_so_cuoi, hg_lenh_khoa_log): chạy "
                           "sql/40-so-lo-ky.sql bằng owner khi Human Governance duyệt — đóng")


class GioiHan:
    """Cửa sổ trượt trong bộ nhớ. Mỗi Gateway (Local, Cloud) có giới hạn riêng: tổng trên kho ≤ số tuyến × toi_da."""

    def __init__(self, toi_da: int = TAN_SUAT_MAC_DINH, cua_so_s: float = 60.0, mono=time.monotonic):
        self.toi_da, self.cua_so_s, self.mono = int(toi_da), float(cua_so_s), mono
        self._q: collections.deque = collections.deque()
        self._lock = threading.Lock()
        self.bi_chan = 0

    def lay(self) -> None:
        with self._lock:
            t = self.mono()
            while self._q and self._q[0] <= t - self.cua_so_s:
                self._q.popleft()
            if len(self._q) >= self.toi_da:
                self.bi_chan += 1
                raise QuaTanSuat(f"quá {self.toi_da} lần áp lô hoặc lệnh khóa trong {int(self.cua_so_s)} giây — thử lại sau")
            self._q.append(t)


def toi_da_phut(env=None) -> int:
    v = (os.environ if env is None else env).get("CFPQ_HG_LO_TOI_DA_PHUT")
    if v in (None, ""):
        return TAN_SUAT_MAC_DINH
    try:
        n = int(v)
    except ValueError:
        n = 0
    if not 1 <= n <= 600:
        raise KhoLoChuaSan("CFPQ_HG_LO_TOI_DA_PHUT phải là số nguyên 1..600 — đóng")
    return n


_GH: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()
_GH_LOCK = threading.Lock()


def gioi_han_cho(engine) -> GioiHan:
    with _GH_LOCK:
        g = _GH.get(engine)
        if g is None:
            g = _GH[engine] = GioiHan(toi_da_phut())
        return g


def _kiem_kich_thuoc(b, chu_ky) -> bytes:
    b = bytes(b) if isinstance(b, (bytes, bytearray)) else b""
    if not 0 < len(b) <= LO_TOI_DA_BYTE:
        raise LoiLoKy(f"lô phải từ 1 tới {LO_TOI_DA_BYTE} byte")
    if not isinstance(chu_ky, str) or len(chu_ky.encode()) > CHU_KY_TOI_DA_BYTE:
        raise LoiLoKy("chữ ký quá dài")
    return b


def _sha(b) -> str:
    return hashlib.sha256(bytes(b) if isinstance(b, (bytes, bytearray)) else b"").hexdigest()


def _gio(c) -> float:
    """Giờ của CSDL dùng chung (PostgreSQL). SQLite chỉ có ở bộ kiểm một tiến trình: dùng giờ tiến trình."""
    if c.dialect.name == "postgresql":
        return float(c.execute(text("SELECT extract(epoch from clock_timestamp())")).scalar())
    return time.time()


def _ghim(bien_ky: str | None, bien_ph: str | None) -> tuple[dict[str, bytes], dict[str, bytes]]:
    """Lọc theo ghim trong mã. Một vân tay vừa ghim làm khóa ký vừa làm khóa phục hồi → đóng cả hai (6789)."""
    if HG_VAN_TAY_GHIM & HG_VAN_TAY_PHUC_HOI_GHIM:
        return {}, {}
    return khoa_tu_bien(bien_ky, HG_VAN_TAY_GHIM), khoa_tu_bien(bien_ph, HG_VAN_TAY_PHUC_HOI_GHIM)


def gio_kho(store) -> float:
    with store.engine.connect() as c:
        return _gio(c)


# ---------------- Luật lệnh khóa (dùng chung cho lúc nhận và lúc chạy lại nhật ký) ----------------
_TRUONG_LENH = {"schema", "lo_id", "moi_truong", "khoa", "so_thu_tu", "ky_luc", "hieu_luc_den", "ly_do", "thu_hoi", "them", "thu_hoi_quyen"}


def _luat_lenh(d: dict, vt: str, moi_truong: str, hieu_luc: dict[str, bytes], da_thu: set[str], ph: dict[str, bytes]) -> dict[str, bytes]:
    if d.get("schema") != SCHEMA_KHOA or d.get("moi_truong") != moi_truong or d.get("khoa") != vt:
        raise LoiLoKy("lệnh khóa sai schema, môi trường hoặc vân tay người ký")
    if set(d) - _TRUONG_LENH:
        raise LoiLoKy("lệnh khóa có trường lạ")
    so = d.get("so_thu_tu")
    if not isinstance(so, int) or isinstance(so, bool) or not 1 <= so < SO_TOI_DA:
        raise LoiLoKy("so_thu_tu phải là số nguyên ≥ 1")
    thu, them, tq = d.get("thu_hoi", []), d.get("them", []), d.get("thu_hoi_quyen", False)
    if not isinstance(thu, list) or not isinstance(them, list) or not isinstance(tq, bool) or not (thu or them):
        raise LoiLoKy("lệnh khóa cần thu_hoi hoặc them; thu_hoi_quyen là true/false")
    if not all(isinstance(x, str) and x.startswith("SHA256:") for x in thu):
        raise LoiLoKy("thu_hoi là danh sách vân tay SHA256:…")
    moi: dict[str, bytes] = {}
    for dong in them:
        k = doc_khoa_cong_khai(dong if isinstance(dong, str) else "")
        if len(k) != 1:
            raise LoiLoKy("mỗi dòng them phải là đúng một khóa ssh-ed25519")
        moi.update(k)
    if vt not in ph and (thu != [vt] or len(moi) > 1):
        raise LoiLoKy("khóa ký chỉ được tự thu hồi chính nó và thêm tối đa một khóa thay thế; thu hồi khóa khác cần khóa phục hồi")
    if any(x in ph for x in list(thu) + list(moi)):
        raise LoiLoKy("lệnh không thu hồi hay thêm khóa phục hồi; khóa phục hồi chỉ đổi trong mã")
    for x in moi:
        if x in da_thu:
            raise LoiLoKy(f"khóa {x} đã bị thu hồi, không thêm lại được")
        if x in hieu_luc:
            raise LoiLoKy(f"khóa {x} đã có")
    return moi


def tap_khoa(c, ky_ghim: dict[str, bytes], ph_ghim: dict[str, bytes], moi_truong: str) -> tuple[dict, set, list]:
    """Chạy lại nhật ký lệnh khóa từ đầu. Trả (khóa ký hiệu lực, vân tay đã thu hồi, cảnh báo [(id, lý do)]).
    Khóa chỉ vào được tập hiệu lực khi có chuỗi lệnh ký hợp lệ nối về khóa ghim trong mã."""
    hl, thu_hoi, canh_bao, cuoi = dict(ky_ghim), set(), [], {}
    for r in c.execute(select(LOG_KHOA).order_by(LOG_KHOA.c.id)):
        try:
            lenh = base64.b64decode(r.lenh_b64, validate=True)
            if hashlib.sha256(lenh).hexdigest() != r.sha256:
                raise LoiLoKy("sha256 của dòng không khớp nội dung")
            vt = kiem_chu_ky(lenh, r.chu_ky, {**hl, **ph_ghim}, NS_KHOA)
            d = _json(lenh)
            if d.get("lo_id") != r.lo_id or vt != r.khoa_ky or d.get("so_thu_tu") != r.so_thu_tu:
                raise LoiLoKy("cột của dòng không khớp lệnh đã ký")
            moi = _luat_lenh(d, vt, moi_truong, hl, thu_hoi, ph_ghim)
            if not (float(d["ky_luc"]) - LECH_CHO_PHEP_S <= float(r.ts) <= float(d["hieu_luc_den"])):
                raise LoiLoKy("lệnh được ghi vào nhật ký ngoài thời hạn của chính nó")
            if d["so_thu_tu"] <= cuoi.get(vt, 0):
                raise LoiLoKy("số thứ tự không tăng trong chuỗi")
        except Exception as e:                                         # dòng không hợp lệ: bỏ qua, không đổi tập khóa
            canh_bao.append((r.id, str(e)[:200]))
            continue
        cuoi[vt] = d["so_thu_tu"]
        for x in d.get("thu_hoi", []):
            thu_hoi.add(x)
            hl.pop(x, None)
        hl.update(moi)
    return hl, thu_hoi, canh_bao


# ---------------- Số thứ tự và sổ lô ----------------
def _dam_bao_dau(c, khoa: str) -> None:
    if c.execute(select(DAU_KHOA.c.khoa).where(DAU_KHOA.c.khoa == khoa)).first():
        return
    try:
        with c.begin_nested():
            c.execute(insert(DAU_KHOA).values(khoa=khoa, so_cuoi=0))
    except IntegrityError:
        pass


def _kiem_gio(now: float, ky: float, den: float) -> None:
    if ky > now + LECH_CHO_PHEP_S:
        raise LoiLoKy("lô ký cho thời điểm trong tương lai")
    if now > den:
        raise LoiLoKy("lô đã hết hạn áp dụng")


def _tieu_so(c, lo_id, khoa, so, sha, loai, ky, den, now, da_thu: set[str] | None = None) -> None:
    _kiem_gio(now, ky, den)
    if da_thu is not None and khoa in da_thu:
        raise LoiLoKy(f"khóa {khoa} đã bị thu hồi")
    _dam_bao_dau(c, khoa)
    n = c.execute(update(DAU_KHOA).where(DAU_KHOA.c.khoa == khoa, DAU_KHOA.c.so_cuoi < so).values(so_cuoi=so)).rowcount
    if n != 1:
        cuoi = c.execute(select(DAU_KHOA.c.so_cuoi).where(DAU_KHOA.c.khoa == khoa)).scalar()
        if cuoi == SO_TOI_DA:
            raise LoiLoKy(f"khóa {khoa} đã bị thu hồi")
        raise LoiLoKy(f"phát lại hoặc lô cũ: số thứ tự {so} không lớn hơn số đã dùng {cuoi}")
    try:
        with c.begin_nested():
            c.execute(insert(SO_LO).values(lo_id=lo_id, loai=loai, khoa=khoa, so_thu_tu=so, sha256=sha, ts=now))
    except IntegrityError as e:
        raise LoiLoKy(f"phát lại: lô {lo_id} đã được nhận trước đó") from e


def nhan_so(engine, lo_id, khoa, so, sha, loai="lo", ky=None, den=None) -> float:
    """Một giao dịch trên kho chung: giờ CSDL, so-sánh-và-đặt số cuối của khóa, ghi lo_id (khóa chính). Trả giờ CSDL lúc nhận."""
    with engine.begin() as c:
        now = _gio(c)
        _tieu_so(c, lo_id, khoa, so, sha, loai, now - 1 if ky is None else ky, now + 1 if den is None else den, now)
        return now


def _ghi_ket_qua(engine, lo_id: str, kq: str, grant_ids: list[str] | None = None) -> None:
    with engine.begin() as c:
        c.execute(insert(KET_QUA).values(lo_id=lo_id, ket_qua=kq[:500], grant_ids=json.dumps(grant_ids or []), ts=_gio(c)))


# ---------------- Kiểm nội dung ----------------
def _num(d, k):
    v = d.get(k)
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        raise LoiLoKy(f"{k} phải là số")
    return float(v)


def _kiem_chung(d: dict, schema: str, vt: str, moi_truong: str, now: float) -> None:
    if d.get("schema") != schema:
        raise LoiLoKy(f"schema phải là {schema}")
    if d.get("moi_truong") != moi_truong:
        raise LoiLoKy(f"lô ký cho môi trường {d.get('moi_truong')!r}, máy chủ này là {moi_truong!r}")
    if d.get("khoa") != vt:
        raise LoiLoKy("trường khoa trong lô không khớp khóa đã ký")
    lo_id = d.get("lo_id")
    if not isinstance(lo_id, str) or not 8 <= len(lo_id) <= 64:
        raise LoiLoKy("lo_id phải là chuỗi 8 đến 64 ký tự")
    so = d.get("so_thu_tu")
    if not isinstance(so, int) or isinstance(so, bool) or not 1 <= so < SO_TOI_DA:
        raise LoiLoKy("so_thu_tu phải là số nguyên ≥ 1")
    ky, den = _num(d, "ky_luc"), _num(d, "hieu_luc_den")
    _kiem_gio(now, ky, den)
    if not 0 < den - ky <= TOI_DA_S:
        raise LoiLoKy("thời hạn áp dụng lô phải trong (0, 7 ngày]")


def _kiem_noi_dung(d: dict, vt: str, moi_truong: str, now: float) -> None:
    _kiem_chung(d, SCHEMA, vt, moi_truong, now)
    if not 0 < _num(d, "ttl_s") <= TOI_DA_S:
        raise LoiLoKy("ttl_s của quyền phải trong (0, 7 ngày]")
    cap, thu = d.get("cap", []), d.get("thu_hoi", [])
    if not isinstance(cap, list) or not isinstance(thu, list) or not (cap or thu):
        raise LoiLoKy("lô cần cap hoặc thu_hoi")
    if set(d) - {"schema", "lo_id", "moi_truong", "khoa", "so_thu_tu", "ky_luc", "hieu_luc_den", "ttl_s", "ly_do", "cap", "thu_hoi"}:
        raise LoiLoKy("lô có trường lạ ở mức gốc (thu hồi / thay khóa dùng lệnh khóa cfp-lenh-khoa/1)")
    if not all(isinstance(g, str) and g for g in thu):
        raise LoiLoKy("thu_hoi là danh sách grant_id")
    for i, m in enumerate(cap):
        if not isinstance(m, dict) or not {"agent", "sbt_id", "branch", "scope"} <= set(m) or \
                set(m) - {"agent", "sbt_id", "branch", "scope", "role", "mission_key"}:
            raise LoiLoKy(f"cap[{i}] sai trường")
        if m["scope"] not in HG_SCOPES:
            raise LoiLoKy(f"cap[{i}].scope ngoài phạm vi Human Governance {HG_SCOPES}")
        if m["scope"] == "execute_approved" and not (m.get("role") and m.get("mission_key")):
            raise LoiLoKy(f"cap[{i}]: execute_approved phải có role và mission_key")


_CAM = {"Cc", "Cf", "Zl", "Zp", "Cs", "Co"}


def _khong_lap(cap):
    d = {}
    for k, v in cap:
        if k in d:
            raise LoiLoKy(f"JSON có khóa lặp {k!r}")
        d[k] = v
    return d


def _so_xau(x):
    raise LoiLoKy(f"JSON có giá trị không hợp lệ {x}")


def _kiem_chu(o, duong="lô") -> None:
    if isinstance(o, str):
        for ch in o:
            if unicodedata.category(ch) in _CAM:
                raise LoiLoKy(f"{duong} chứa ký tự điều khiển hoặc ẩn U+{ord(ch):04X}")
    elif isinstance(o, dict):
        for k, v in o.items():
            _kiem_chu(k, duong)
            _kiem_chu(v, f"{duong}.{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o):
            _kiem_chu(v, f"{duong}[{i}]")


def _json(b: bytes) -> dict:
    try:
        t = b.decode("utf-8")
    except Exception as e:
        raise LoiLoKy("lô không phải UTF-8") from e
    if t.startswith("\ufeff"):
        raise LoiLoKy("lô có BOM")
    try:
        d = json.loads(t, object_pairs_hook=_khong_lap, parse_constant=_so_xau)
    except LoiLoKy:
        raise
    except Exception as e:
        raise LoiLoKy("lô không phải JSON") from e
    if not isinstance(d, dict):
        raise LoiLoKy("lô phải là object")
    _kiem_chu(d)
    return d




def nhan_lo(engine, lo: bytes, chu_ky: str, bien_ky: str | None, bien_ph: str | None, moi_truong: str,
            truoc_khi_tieu=None, schema: str = SCHEMA, loai: str = "lo") -> tuple[dict, str, str]:
    """Nhận một lô ở bất kỳ Gateway nào (Local, Cloud). bien_ky, bien_ph: giá trị THÔ của biến môi trường; ghim áp ngay tại đây."""
    _san_sang(engine, moi_truong)
    ky_g, ph_g = _ghim(bien_ky, bien_ph)
    with engine.connect() as c:
        keys, da_thu, _ = tap_khoa(c, ky_g, ph_g, moi_truong)
        now = _gio(c)
    if not keys:
        raise KhoLoChuaSan("không có khóa ký hiệu lực (biến môi trường, danh sách ghim trong mã, chuỗi lệnh khóa) — đóng")
    vt = kiem_chu_ky(lo, chu_ky, keys, NAMESPACE)
    d = _json(lo)
    if schema == SCHEMA:
        _kiem_noi_dung(d, vt, moi_truong, now)
    else:
        _kiem_quyet_dinh(d, vt, moi_truong, now)
    if truoc_khi_tieu:
        truoc_khi_tieu(d)
    sha = hashlib.sha256(lo).hexdigest()
    with engine.begin() as c:
        now = _gio(c)
        _tieu_so(c, d["lo_id"], vt, d["so_thu_tu"], sha, loai, d["ky_luc"], d["hieu_luc_den"], now, da_thu)
    return d, vt, sha


# ---------------- Áp lô cấp quyền ----------------
def _credential(auth, m: dict) -> str:
    from .agent_auth import AgentCredential
    now = auth.store.clock()
    with auth.store._tx() as s:
        ids = list(s.scalars(select(AgentCredential.credential_id).where(
            AgentCredential.agent == m["agent"], AgentCredential.sbt_id == m["sbt_id"], AgentCredential.branch == m["branch"],
            AgentCredential.revoked.is_(False), AgentCredential.expires > now)))
    if len(ids) != 1:
        raise LoiLoKy(f"{m['agent']}@{m['sbt_id']}/{m['branch']}: cần đúng 1 token còn hiệu lực, thấy {len(ids)}")
    return ids[0]


def _audit(auth, ev: str, ref: str, data: dict) -> None:
    with auth.store._tx() as s:
        auth.store._audit(s, ev, ref, "HG", data)          # actor_branch là VARCHAR(4) trên PostgreSQL


def _chot(engine, lo_id: str, vt: str, da_cap: list[str]) -> None:
    """Một giao dịch: khóa hàng số thứ tự của khóa ký; nếu khóa đã bị thu hồi (số tối đa) thì báo lỗi để nơi gọi thu hồi quyền vừa cấp;
    nếu không, ghi kết quả DA_AP kèm grant_ids. Lệnh thu hồi khóa đặt số tối đa trên cùng hàng trước khi đọc grant_ids, nên hai việc xếp hàng."""
    with engine.begin() as c:
        so = c.execute(select(DAU_KHOA.c.so_cuoi).where(DAU_KHOA.c.khoa == vt).with_for_update()).scalar()
        if so is None or so >= SO_TOI_DA:
            raise LoiLoKy(f"khóa {vt} bị thu hồi trong lúc lô đang cấp quyền")
        c.execute(insert(KET_QUA).values(lo_id=lo_id, ket_qua="DA_AP", grant_ids=json.dumps(da_cap), ts=_gio(c)))


def ap_lo_ky(auth, lo: bytes, chu_ky: str, bien_ky: str | None, bien_ph: str | None, moi_truong: str) -> dict:
    gioi_han_cho(auth.store.engine).lay()                                # quá tần suất: 429, không audit
    sha = _sha(lo)
    try:
        return _ap(auth, _kiem_kich_thuoc(lo, chu_ky), chu_ky, bien_ky, bien_ph, moi_truong, sha)
    except LoiLoKy as e:
        _audit(auth, "HG_LO_KY_TU_CHOI", f"LOKY-{sha[:16]}", {"sha256": sha, "ly_do": str(e)[:300]})
        raise


def _ap(auth, lo, chu_ky, bien_ky, bien_ph, moi_truong, sha):
    eng = auth.store.engine
    ke_hoach = []
    d, vt, _ = nhan_lo(eng, lo, chu_ky, bien_ky, bien_ph, moi_truong,
                       truoc_khi_tieu=lambda dd: ke_hoach.extend((m, _credential(auth, m)) for m in dd.get("cap", [])))
    lo_id, so = d["lo_id"], d["so_thu_tu"]
    ref = f"LOKY-{so}-{lo_id[:8]}"
    with eng.connect() as c:
        ttl = min(float(d["ttl_s"]), float(d["hieu_luc_den"]) - _gio(c))     # quyền không sống quá hạn lô
    if ttl <= 0:
        _ghi_ket_qua(eng, lo_id, "LOI: lô hết hạn lúc cấp")
        raise LoiLoKy("lô hết hạn lúc cấp")
    from .agent_auth import DA_XAC_MINH_LO_KY                          # dấu nội bộ: lô đã qua chữ ký và mọi điều kiện
    da_cap, da_thu = [], []
    try:
        for m, cid in ke_hoach:
            g = auth.hg_grant(DA_XAC_MINH_LO_KY, cid, m["scope"], ref, role=m.get("role", ""),
                              mission_key=m.get("mission_key", ""), ttl_s=ttl)
            da_cap.append(g["grant_id"])
        for gid in d.get("thu_hoi", []):
            auth.revoke_grant(gid)
            da_thu.append(gid)
        _chot(eng, lo_id, vt, da_cap)                                    # chốt dưới khóa hàng của khóa ký
    except Exception as e:
        for gid in da_cap:
            auth.revoke_grant(gid)
        _ghi_ket_qua(eng, lo_id, f"LOI: {e}")
        raise LoiLoKy(f"lô {ref} dừng: {e}. Đã thu hồi {len(da_cap)} quyền vừa cấp; số thứ tự {so} đã tiêu, cần lô mới.") from e
    out = {"lo_id": lo_id, "so_thu_tu": so, "khoa": vt, "sha256": sha, "da_cap": len(da_cap), "da_thu_hoi": len(da_thu)}
    _audit(auth, "HG_LO_KY_DA_AP", ref, {**out, "grant_ids": da_cap, "thu_hoi": da_thu, "hieu_luc_den": d["hieu_luc_den"],
                                         "ttl_s": ttl})
    return {**out, "grant_ids": da_cap}


# ---------------- Lệnh khóa: thu hồi, thay thế, phục hồi ----------------
def ap_lenh_khoa(engine, lenh: bytes, chu_ky: str, bien_ky: str | None, bien_ph: str | None, moi_truong: str, auth=None) -> dict:
    gioi_han_cho(engine).lay()
    sha = _sha(lenh)
    try:
        _san_sang(engine, moi_truong)
        out = _lenh(engine, _kiem_kich_thuoc(lenh, chu_ky), chu_ky, bien_ky, bien_ph, moi_truong, sha, auth)
    except LoiLoKy as e:
        if auth is not None:
            _audit(auth, "HG_LENH_KHOA_TU_CHOI", f"KHOA-{sha[:16]}", {"sha256": sha, "ly_do": str(e)[:300]})
        raise
    if auth is not None:
        _audit(auth, "HG_LENH_KHOA_DA_AP", f"KHOA-{out['so_thu_tu']}-{out['lo_id'][:8]}", out)
    return out


def _kiem_lenh(c, lenh, chu_ky, ky_g, ph_g, moi_truong):
    hl, da_thu, _ = tap_khoa(c, ky_g, ph_g, moi_truong)
    if not (hl or ph_g):
        raise KhoLoChuaSan("chưa có khóa nào — đóng")
    vt = kiem_chu_ky(lenh, chu_ky, {**hl, **ph_g}, NS_KHOA)
    d = _json(lenh)
    _kiem_chung(d, SCHEMA_KHOA, vt, moi_truong, _gio(c))
    moi = _luat_lenh(d, vt, moi_truong, hl, da_thu, ph_g)
    return vt, d, moi, da_thu


def _lenh(engine, lenh, chu_ky, bien_ky, bien_ph, moi_truong, sha, auth):
    ky_g, ph_g = _ghim(bien_ky, bien_ph)
    with engine.connect() as c:
        _kiem_lenh(c, lenh, chu_ky, ky_g, ph_g, moi_truong)               # kiểm trước, không giữ khóa
    with engine.begin() as c:
        _dam_bao_dau(c, KHOA_LENH)                                       # tuần tự hóa mọi lệnh khóa (khóa hàng)
        c.execute(update(DAU_KHOA).where(DAU_KHOA.c.khoa == KHOA_LENH).values(so_cuoi=DAU_KHOA.c.so_cuoi + 1))
        vt, d, moi, da_thu = _kiem_lenh(c, lenh, chu_ky, ky_g, ph_g, moi_truong)   # kiểm lại trên chuỗi mới nhất
        now = _gio(c)
        _tieu_so(c, d["lo_id"], vt, d["so_thu_tu"], sha, "lenh_khoa", d["ky_luc"], d["hieu_luc_den"], now, da_thu)
        dong = dict(lo_id=d["lo_id"], khoa_ky=vt, so_thu_tu=d["so_thu_tu"], lenh_b64=base64.b64encode(lenh).decode(),
                    chu_ky=chu_ky, sha256=sha)
        if c.dialect.name != "postgresql":                               # PostgreSQL: CSDL tự ghi giờ chèn (sql/40, trigger)
            dong["ts"] = now
        c.execute(insert(LOG_KHOA).values(**dong))
        thu = list(d.get("thu_hoi", []))
        for x in thu:                                                    # lô của khóa bị thu hồi trượt so-sánh-và-đặt ngay
            _dam_bao_dau(c, x)
            c.execute(update(DAU_KHOA).where(DAU_KHOA.c.khoa == x).values(so_cuoi=SO_TOI_DA))
        gids = []
        if d.get("thu_hoi_quyen") and thu:
            lo_ids = [r[0] for r in c.execute(select(SO_LO.c.lo_id).where(SO_LO.c.khoa.in_(thu), SO_LO.c.loai == "lo"))]
            for (g,) in c.execute(select(KET_QUA.c.grant_ids).where(KET_QUA.c.lo_id.in_(lo_ids))) if lo_ids else []:
                gids += json.loads(g or "[]")
    da_thu_quyen = 0
    if gids and auth is not None:
        from .agent_auth import HgGrant
        with auth.store._tx() as s:
            con = set(s.scalars(select(HgGrant.grant_id).where(HgGrant.grant_id.in_(gids), HgGrant.revoked.is_(False))))
        for g in sorted(con):
            auth.revoke_grant(g)
            da_thu_quyen += 1
    return {"lo_id": d["lo_id"], "so_thu_tu": d["so_thu_tu"], "khoa_ky": vt, "vai": "phuc_hoi" if vt in ph_g else "ky",
            "sha256": sha, "da_thu_hoi_khoa": thu, "da_them_khoa": list(moi), "da_thu_hoi_quyen": da_thu_quyen}


def ghi_audit_khoi_dong(auth, bien_ky: str | None, bien_ph: str | None, moi_truong: str) -> dict:
    """Mỗi lần khởi động: ghi danh sách vân tay đang dùng (đã ghim, sau chuỗi lệnh); khác lần trước → HG_KHOA_THAY_DOI;
    nhật ký lệnh khóa có dòng không hợp lệ → HG_KHOA_CANH_BAO (dấu hiệu bị ghi thẳng vào CSDL)."""
    from .sbt.store import Audit
    ky_g, ph_g = _ghim(bien_ky, bien_ph)
    with auth.store.engine.connect() as c:
        hl, _, canh_bao = tap_khoa(c, ky_g, ph_g, moi_truong)
    hien = {"ky": sorted(hl), "phuc_hoi": sorted(ph_g)}
    with auth.store._tx() as s:
        truoc = s.scalars(select(Audit.data).where(Audit.event.in_(("HG_KHOA_KHOI_DONG", "HG_KHOA_THAY_DOI")))
                          .order_by(Audit.seq.desc()).limit(1)).first()
        cu = (json.loads(truoc) if isinstance(truoc, str) else truoc)["hien"] if truoc else None
        ev = "HG_KHOA_KHOI_DONG" if cu in (None, hien) else "HG_KHOA_THAY_DOI"
        auth.store._audit(s, ev, "khoa-hg", "HG", {"hien": hien, "truoc": cu})
        if canh_bao:
            auth.store._audit(s, "HG_KHOA_CANH_BAO", "khoa-hg", "HG", {"dong_khong_hop_le": canh_bao})
    return {"su_kien": ev, "hien": hien, "truoc": cu, "canh_bao": canh_bao}


# ---------------- Quyết định đề xuất của bảng vận hành (thay X-HG-Token) ----------------
def _kiem_quyet_dinh(d: dict, vt: str, moi_truong: str, now: float) -> None:
    _kiem_chung(d, SCHEMA_QUYET_DINH, vt, moi_truong, now)
    if set(d) - {"schema", "lo_id", "moi_truong", "khoa", "so_thu_tu", "ky_luc", "hieu_luc_den", "ly_do", "de_xuat", "quyet_dinh",
                 "ghi_chu"}:
        raise LoiLoKy("quyết định có trường lạ")
    if not isinstance(d.get("de_xuat"), str) or not 1 <= len(d["de_xuat"]) <= 128:
        raise LoiLoKy("de_xuat phải là mã đề xuất (1..128 ký tự)")
    if d.get("quyet_dinh") not in ("APPROVED", "REJECTED"):
        raise LoiLoKy("quyet_dinh phải là APPROVED hoặc REJECTED")
    if not isinstance(d.get("ghi_chu", ""), str) or len(d.get("ghi_chu", "")) > 2000:
        raise LoiLoKy("ghi_chu tối đa 2000 ký tự")


def ap_quyet_dinh_ky(auth, tai_lieu: bytes, chu_ky: str, bien_ky: str | None, bien_ph: str | None, moi_truong: str, ghi,
                     de_xuat: str) -> dict:
    """Tài liệu ký cfp-quyet-dinh/1 (namespace lô, schema riêng: không dùng được làm lô cấp quyền và ngược lại). Đúng đề xuất trên
    đường dẫn; tiêu số thứ tự như lô; ghi(proposal_id, decision, hg_ref, note) chỉ ghi quyết định, không áp dụng thay đổi."""
    gioi_han_cho(auth.store.engine).lay()
    eng = auth.store.engine
    sha = hashlib.sha256(bytes(tai_lieu) if isinstance(tai_lieu, (bytes, bytearray)) else b"").hexdigest()
    try:
        b = _kiem_kich_thuoc(tai_lieu, chu_ky)

        def dung_de_xuat(d):
            if d["de_xuat"] != de_xuat:
                raise LoiLoKy("quyết định ký cho đề xuất khác")
        d, vt, _ = nhan_lo(eng, b, chu_ky, bien_ky, bien_ph, moi_truong, truoc_khi_tieu=dung_de_xuat,
                           schema=SCHEMA_QUYET_DINH, loai="quyet_dinh")
        ref = f"LOKY-{d['so_thu_tu']}-{d['lo_id'][:8]}"
        try:
            kq = ghi(d["de_xuat"], d["quyet_dinh"], ref, d.get("ghi_chu", ""))
        except Exception as e:
            _ghi_ket_qua(eng, d["lo_id"], f"LOI: {e}")
            raise LoiLoKy(f"quyết định {ref} dừng: {e}. Số thứ tự {d['so_thu_tu']} đã tiêu, cần tài liệu mới.") from e
        _ghi_ket_qua(eng, d["lo_id"], "DA_AP")
    except LoiLoKy as e:
        _audit(auth, "HG_QUYET_DINH_KY_TU_CHOI", f"QD-{sha[:16]}", {"sha256": sha, "ly_do": str(e)[:300]})
        raise
    _audit(auth, "HG_QUYET_DINH_KY_DA_AP", ref, {"lo_id": d["lo_id"], "so_thu_tu": d["so_thu_tu"], "khoa": vt, "sha256": sha,
                                                 "de_xuat": d["de_xuat"], "quyet_dinh": d["quyet_dinh"]})
    return kq


# ---------------- Migration owner (chỉ soạn; áp lên Supabase cần Human Governance duyệt) ----------------
SQL_40 = pathlib.Path(__file__).resolve().parent.parent / "sql" / "40-so-lo-ky.sql"


def sql_migration() -> str:
    """Nội dung sql/40-so-lo-ky.sql (bản 4 của 6788 + loai 'quyet_dinh'): schema cfpq_sbt, role cfpq_sbt_app. Chỉ tạo mới, trigger chỉ
    ghi thêm, số chỉ tăng, giờ chèn nhật ký lệnh do CSDL ghi, quyền theo cột, RLS + FORCE. Không DELETE, không TRUNCATE."""
    return SQL_40.read_text(encoding="utf-8")


def migrate_lo_ky_pg(url: str) -> dict:
    """Chạy bằng tài khoản owner, chỉ khi Human Governance duyệt. Chạy lại được."""
    import psycopg
    if not url.startswith(("postgresql://", "postgresql+psycopg://", "postgres://")):
        raise ValueError("migrate_lo_ky_pg chỉ dùng cho PostgreSQL")
    raw = url.replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(raw, autocommit=True) as c:
        c.execute(sql_migration())
    return {"schema": "cfpq_sbt", "tables": list(BANG), "runtime_role": "cfpq_sbt_app", "rls": "ENABLE+FORCE",
            "sha256": hashlib.sha256(SQL_40.read_bytes()).hexdigest()}
