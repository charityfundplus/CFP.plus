"""6789 • Cơ chế thường trực trên máy cho SBT, Team SBT và Tổng Team SBT (HG 21/12/2026 22:35Z mục 4).

Một tiến trình thường trực trên mỗi máy (Lenovo Local, VPS) giữ nhiều "khe": mỗi khe là một tác nhân đã đăng ký ở
Gateway 3.0 (worker_id hiện hữu, thuộc một SBT, Team SBT hoặc Tổng Team SBT) do một SI AI vận hành. Mỗi lượt:

1. Đo máy thật: RAM còn trống, CPU đang dùng, số việc đang chạy trên máy.
2. Tính ngân sách token còn lại của từng SI AI theo giờ và theo ngày (sổ ghi tại máy, không chứa token).
3. Báo nhịp tim cho Gateway 3.0 kèm tài nguyên thật: ram_mb, cpu_ranh_pct, token_con, cho_trong. Bộ giao việc hiện
   hữu (dispatch.py) đã so payload.tai_nguyen của việc với các số này, nên việc cần nhiều token hoặc RAM chỉ đến khe đủ.
4. Với từng việc được giao: nhận nếu máy còn sức, SI AI còn token, khe có năng lực và còn chỗ; nếu không thì TRẢ việc
   kèm lý do (QUA_TAI, HET_TOKEN, KHONG_CO_NANG_LUC, DAY_KHE). Gateway giao ngay cho Team dự phòng (cùng Chương →
   cùng Nhóm → bất kỳ), không tính lượt thử. Đó là chuyển giao nhiệm vụ theo năng lực thực tế.

Hai chế độ:
- quan_sat (mặc định): chỉ đo và lập kế hoạch, KHÔNG gọi Gateway, không nhận việc. Dùng để nghiệm thu trên máy.
- nhan_viec: chỉ chạy khi cấu hình ghi nhan_viec VÀ biến môi trường CFPQ_THUONG_TRUC_NHAN_VIEC=1 (Human Governance
  bật riêng). Kể cả khi bật, tác nhân vẫn cần token riêng có quyền execute_approved do HG cấp: cơ chế này không cấp
  token, ID, quyền hay nhiệm vụ nào. Không tự ACK: kết quả luôn chờ kiểm chứng độc lập.

Token tác nhân đọc từ biến môi trường do người vận hành đặt (tên biến ghi trong cấu hình), không bao giờ ghi vào sổ,
Evidence hay nhật ký. Chỉ thư viện chuẩn; client là đối tượng .get/.post kiểu httpx (TestClient khi thử cục bộ).
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import sys
import time
from dataclasses import dataclass, field
from typing import Any, Callable

CAP = ("sbt", "team_sbt", "tong_team")
CHE_DO = ("quan_sat", "nhan_viec")
LY_DO = ("QUA_TAI", "HET_TOKEN", "KHONG_CO_NANG_LUC", "DAY_KHE")
_ID = re.compile(r"^[0-9]+$")
_TEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_BIEN = re.compile(r"^[A-Z][A-Z0-9_]{2,63}$")
BIEN_BAT = "CFPQ_THUONG_TRUC_NHAN_VIEC"


class LoiThuongTruc(ValueError):
    pass


# ---------------------------------------------------------------- cấu hình
@dataclass(frozen=True)
class Khe:
    worker_id: str
    sbt_id: str
    branch: str
    cap: str
    si_ai: str
    nang_luc: tuple[str, ...]
    token_bien: str
    max_dong_thoi: int = 1


@dataclass(frozen=True)
class CauHinh:
    may: str
    che_do: str
    ram_trong_toi_thieu_mb: int
    cpu_toi_da_pct: float
    so_viec_may_toi_da: int
    ngan_sach: dict[str, dict[str, int]]
    khe: tuple[Khe, ...]
    so_ngan_sach: str = ""


def _so(x: Any, ten: str, lo: float, hi: float) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not lo <= x <= hi:
        raise LoiThuongTruc(f"{ten} phải là số trong [{lo}, {hi}]")
    return x


def doc_cau_hinh(d: dict, id_hien_huu: Callable[[str], bool] | None = None,
                 nang_luc_hop_le: set[str] | None = None) -> CauHinh:
    """Kiểm chặt cấu hình. id_hien_huu: hàm kiểm ID Số có trong danh mục hiện hữu (không cấp ID mới)."""
    if not isinstance(d, dict):
        raise LoiThuongTruc("cấu hình phải là object")
    la = set(d) - {"may", "che_do", "gioi_han_may", "ngan_sach_token", "khe", "so_ngan_sach", "ghi_chu"}
    if la:
        raise LoiThuongTruc(f"khoá lạ: {sorted(la)}")
    may = d.get("may")
    if not isinstance(may, str) or not _TEN.match(may):
        raise LoiThuongTruc("may: tên máy (chữ, số, . _ -)")
    che_do = d.get("che_do", "quan_sat")
    if che_do not in CHE_DO:
        raise LoiThuongTruc(f"che_do phải thuộc {CHE_DO}")
    g = d.get("gioi_han_may") or {}
    if set(g) - {"ram_trong_toi_thieu_mb", "cpu_toi_da_pct", "so_viec_may_toi_da"}:
        raise LoiThuongTruc("gioi_han_may: chỉ nhận ram_trong_toi_thieu_mb, cpu_toi_da_pct, so_viec_may_toi_da")
    ram = int(_so(g.get("ram_trong_toi_thieu_mb", 1024), "ram_trong_toi_thieu_mb", 128, 1_000_000))
    cpu = float(_so(g.get("cpu_toi_da_pct", 85), "cpu_toi_da_pct", 5, 100))
    sv = int(_so(g.get("so_viec_may_toi_da", 2), "so_viec_may_toi_da", 1, 64))
    ns_raw = d.get("ngan_sach_token") or {}
    if not isinstance(ns_raw, dict):
        raise LoiThuongTruc("ngan_sach_token phải là object {si_ai: {gio, ngay}}")
    ns: dict[str, dict[str, int]] = {}
    for si, v in ns_raw.items():
        if not _TEN.match(str(si)) or not isinstance(v, dict) or set(v) - {"gio", "ngay"} or not v:
            raise LoiThuongTruc(f"ngan_sach_token.{si}: cần {{gio, ngay}} là số nguyên")
        ns[si] = {k: int(_so(n, f"ngan_sach_token.{si}.{k}", 0, 1_000_000_000)) for k, n in v.items()}
    khe_raw = d.get("khe")
    if not isinstance(khe_raw, list) or not 1 <= len(khe_raw) <= 64:
        raise LoiThuongTruc("khe: danh sách 1..64 khe")
    khe, thay = [], set()
    for i, k in enumerate(khe_raw):
        w = f"khe[{i}]"
        if not isinstance(k, dict):
            raise LoiThuongTruc(f"{w} phải là object")
        la = set(k) - {"worker_id", "sbt_id", "branch", "cap", "si_ai", "nang_luc", "token_bien", "max_dong_thoi"}
        if la:
            raise LoiThuongTruc(f"{w}: khoá lạ {sorted(la)}")
        wid, sbt, br = k.get("worker_id"), str(k.get("sbt_id", "")), str(k.get("branch", ""))
        if not isinstance(wid, str) or not _TEN.match(wid) or wid in thay:
            raise LoiThuongTruc(f"{w}.worker_id thiếu, sai dạng hoặc trùng")
        thay.add(wid)
        if not _ID.match(sbt):
            raise LoiThuongTruc(f"{w}.sbt_id phải là ID Số")
        if id_hien_huu is not None and not id_hien_huu(sbt):
            raise LoiThuongTruc(f"{w}.sbt_id {sbt} không có trong danh mục hiện hữu (không cấp ID mới)")
        if br not in ("6789", "6788", "6776"):
            raise LoiThuongTruc(f"{w}.branch phải là 6789, 6788 hoặc 6776")
        if k.get("cap") not in CAP:
            raise LoiThuongTruc(f"{w}.cap phải thuộc {CAP}")
        si = k.get("si_ai")
        if si not in ns:
            raise LoiThuongTruc(f"{w}.si_ai {si!r} chưa có ngân sách token trong ngan_sach_token")
        nl = k.get("nang_luc")
        if not isinstance(nl, list) or not nl or not all(isinstance(x, str) for x in nl):
            raise LoiThuongTruc(f"{w}.nang_luc: danh sách loại việc")
        if nang_luc_hop_le is not None and set(nl) - nang_luc_hop_le:
            raise LoiThuongTruc(f"{w}.nang_luc không tồn tại: {sorted(set(nl) - nang_luc_hop_le)}")
        tb = k.get("token_bien")
        if not isinstance(tb, str) or not _BIEN.match(tb):
            raise LoiThuongTruc(f"{w}.token_bien: TÊN biến môi trường chứa token (chữ hoa), không phải token")
        if tb.startswith("CFPQ_HG") or tb == "CFPQ_API_TOKEN":
            raise LoiThuongTruc(f"{w}.token_bien: không dùng token Human Governance hay token người vận hành")
        md = int(_so(k.get("max_dong_thoi", 1), f"{w}.max_dong_thoi", 1, 16))
        khe.append(Khe(wid, sbt, br, k["cap"], si, tuple(sorted(set(nl))), tb, md))
    so = d.get("so_ngan_sach", "")
    if not isinstance(so, str):
        raise LoiThuongTruc("so_ngan_sach phải là đường dẫn")
    return CauHinh(may, che_do, ram, cpu, sv, ns, tuple(khe), so)


# ---------------------------------------------------------------- đo máy
class DoMay:
    """RAM trống (MB) và CPU đang dùng (%) bằng thư viện chuẩn. Linux: /proc; Windows: GlobalMemoryStatusEx và
    GetSystemTimes. Không đo được thì trả None (lượt đó coi như máy không đủ điều kiện nhận việc)."""

    def __init__(self):
        self._cpu_truoc: tuple[float, float] | None = None

    def __call__(self) -> dict:
        return {"ram_trong_mb": self._ram(), "cpu_pct": self._cpu()}

    @staticmethod
    def _ram() -> int | None:
        try:
            if sys.platform.startswith("win"):
                import ctypes

                class MS(ctypes.Structure):
                    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
                m = MS()
                m.dwLength = ctypes.sizeof(MS)
                if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
                    return None
                return int(m.ullAvailPhys // (1024 * 1024))
            for line in pathlib.Path("/proc/meminfo").read_text().splitlines():
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) // 1024
        except Exception:
            return None
        return None

    def _mau_cpu(self) -> tuple[float, float] | None:
        """(tổng, rảnh) tích lũy."""
        try:
            if sys.platform.startswith("win"):
                import ctypes
                ft = [ctypes.c_ulonglong() for _ in range(3)]
                if not ctypes.windll.kernel32.GetSystemTimes(*[ctypes.byref(x) for x in ft]):
                    return None
                ran, nhan, nguoi = (x.value for x in ft)      # kernel đã gồm thời gian rảnh
                return float(nhan + nguoi), float(ran)
            f = pathlib.Path("/proc/stat").read_text().splitlines()[0].split()[1:]
            v = [float(x) for x in f]
            return sum(v), v[3] + (v[4] if len(v) > 4 else 0.0)
        except Exception:
            return None

    def _cpu(self) -> float | None:
        a = self._mau_cpu()
        if a is None:
            return None
        b, self._cpu_truoc = self._cpu_truoc, a
        if b is None:
            time.sleep(0.2)
            b, a = a, self._mau_cpu()
            if a is None:
                return None
            self._cpu_truoc = a
        tong, ranh = a[0] - b[0], a[1] - b[1]
        return None if tong <= 0 else round(max(0.0, min(100.0, 100.0 * (1 - ranh / tong))), 1)


# ---------------------------------------------------------------- ngân sách token
class NganSach:
    """Sổ token đã dùng theo SI AI, cửa sổ trượt 1 giờ và 24 giờ. Ghi tệp JSON tại máy (chỉ số, không bí mật)."""

    def __init__(self, gioi_han: dict[str, dict[str, int]], tep: str = "", clock: Callable[[], float] = time.time):
        self.gioi_han = gioi_han
        self.tep = pathlib.Path(tep) if tep else None
        self.clock = clock
        self.so: dict[str, list[list[float]]] = {}
        if self.tep and self.tep.is_file():
            raw = json.loads(self.tep.read_text(encoding="utf-8"))
            self.so = {k: [[float(t), float(n)] for t, n in v] for k, v in raw.items() if k in gioi_han}

    def _don(self, now: float) -> None:
        for k in self.so:
            self.so[k] = [x for x in self.so[k] if now - x[0] < 86400]

    def da_dung(self, si_ai: str, now: float | None = None) -> dict[str, int]:
        now = self.clock() if now is None else now
        rows = self.so.get(si_ai, [])
        return {"gio": int(sum(n for t, n in rows if now - t < 3600)),
                "ngay": int(sum(n for t, n in rows if now - t < 86400))}

    def con_lai(self, si_ai: str, now: float | None = None) -> int:
        gh = self.gioi_han.get(si_ai)
        if gh is None:
            return 0
        d = self.da_dung(si_ai, now)
        return max(0, min(gh.get(k, 10**12) - d[k] for k in ("gio", "ngay")))

    def ghi(self, si_ai: str, n: int) -> None:
        now = self.clock()
        self.so.setdefault(si_ai, []).append([now, float(max(0, int(n)))])
        self._don(now)
        if self.tep:
            self.tep.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.tep.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.so), encoding="utf-8")
            os.replace(tmp, self.tep)


# ---------------------------------------------------------------- thường trực
def _bearer(t: str) -> dict:
    return {"Authorization": f"Bearer {t}"}


def _js(r) -> Any:
    try:
        return r.json()
    except Exception:
        return {"_text": getattr(r, "text", "")[:200]}


def token_can(viec: dict) -> int:
    """Số token việc cần: payload.tai_nguyen.token_con (điều kiện giao) hoặc payload.params.token_uoc."""
    p = viec.get("payload") or {}
    n = (p.get("tai_nguyen") or {}).get("token_con")
    if n is None:
        n = (p.get("params") or {}).get("token_uoc", 0)
    return int(n) if isinstance(n, (int, float)) and not isinstance(n, bool) and n > 0 else 0


class ThuongTruc:
    def __init__(self, cfg: CauHinh, client=None, xu_ly: dict[str, Callable[[dict, int], dict]] | None = None,
                 do_may: Callable[[], dict] | None = None, ngan_sach: NganSach | None = None,
                 env: dict | None = None, clock: Callable[[], float] = time.time):
        self.cfg = cfg
        self.client = client
        self.xu_ly = xu_ly or {}
        self.do_may = do_may or DoMay()
        self.ngan_sach = ngan_sach or NganSach(cfg.ngan_sach, cfg.so_ngan_sach, clock)
        self.env = os.environ if env is None else env
        self.clock = clock
        self.dang_chay: dict[str, int] = {k.worker_id: 0 for k in cfg.khe}

    def duoc_nhan_viec(self) -> bool:
        return self.cfg.che_do == "nhan_viec" and self.env.get(BIEN_BAT) == "1"

    def _may(self, m: dict) -> tuple[bool, str]:
        ram, cpu = m.get("ram_trong_mb"), m.get("cpu_pct")
        if ram is None or cpu is None:
            return False, "khong_do_duoc"
        if ram < self.cfg.ram_trong_toi_thieu_mb:
            return False, "ram"
        if cpu > self.cfg.cpu_toi_da_pct:
            return False, "cpu"
        if sum(self.dang_chay.values()) >= self.cfg.so_viec_may_toi_da:
            return False, "so_viec"
        return True, ""

    def _tai_nguyen(self, k: Khe, m: dict, may_ok: bool) -> dict:
        cho = 0
        if may_ok:
            cho = min(k.max_dong_thoi - self.dang_chay[k.worker_id],
                      self.cfg.so_viec_may_toi_da - sum(self.dang_chay.values()))
        ram, cpu = m.get("ram_trong_mb"), m.get("cpu_pct")
        return {"ram_mb": float(0 if ram is None else ram), "cpu_ranh_pct": float(0 if cpu is None else 100 - cpu),
                "token_con": float(self.ngan_sach.con_lai(k.si_ai)), "cho_trong": float(max(0, cho))}

    def quyet_dinh(self, k: Khe, viec: dict, may: tuple[bool, str]) -> tuple[bool, str]:
        """Nhận hay trả một việc được giao. Trả về (nhan, ly_do)."""
        if not may[0]:
            return False, f"QUA_TAI:{may[1]}"
        if viec.get("kind") not in k.nang_luc or viec.get("kind") not in self.xu_ly:
            return False, "KHONG_CO_NANG_LUC"
        if self.dang_chay[k.worker_id] >= k.max_dong_thoi:
            return False, "DAY_KHE"
        can = token_can(viec)
        if can > self.ngan_sach.con_lai(k.si_ai) or (can == 0 and self.ngan_sach.con_lai(k.si_ai) == 0):
            return False, "HET_TOKEN"
        return True, ""

    def luot(self) -> dict:
        """Một lượt thường trực. Trả Evidence (không chứa token)."""
        m = self.do_may()
        may = self._may(m)
        ev: dict[str, Any] = {"may": self.cfg.may, "luc": round(self.clock(), 3), "che_do": self.cfg.che_do,
                              "nhan_viec_bat": self.duoc_nhan_viec(), "do_may": m,
                              "may_du_suc": may[0], "ly_do_may": may[1] or None, "khe": []}
        for k in self.cfg.khe:
            tn = self._tai_nguyen(k, m, may[0])
            row: dict[str, Any] = {"worker_id": k.worker_id, "sbt_id": k.sbt_id, "cap": k.cap, "si_ai": k.si_ai,
                                   "tai_nguyen_bao": tn, "ngan_sach_da_dung": self.ngan_sach.da_dung(k.si_ai),
                                   "co_token": bool(self.env.get(k.token_bien)), "viec": []}
            ev["khe"].append(row)
            if not self.duoc_nhan_viec():
                row["ke_hoach"] = ("se_nhan_viec" if may[0] and tn["token_con"] > 0 and tn["cho_trong"] > 0
                                   else "se_tra_viec")
                continue
            tok = self.env.get(k.token_bien)
            if not tok or self.client is None:
                row["loi"] = "chua_co_token_hoac_client"
                continue
            r = self.client.post(f"/gw3/workers/{k.worker_id}/heartbeat", json={"tai_nguyen": tn},
                                 headers=_bearer(tok))
            row["nhip_tim"] = r.status_code
            if r.status_code != 200:
                continue
            for v in _js(r).get("viec", []):
                if not v.get("can_xac_nhan"):
                    continue
                nhan, ly_do = self.quyet_dinh(k, v, may)
                rec = {"task_id": v["task_id"], "kind": v.get("kind"), "token_can": token_can(v)}
                if not nhan:
                    d = self.client.post(f"/gw3/tasks/{v['task_id']}/decline", headers=_bearer(tok),
                                         json={"worker_id": k.worker_id, "fence": v["fence"], "ly_do": ly_do})
                    rec.update(quyet_dinh="tra", ly_do=ly_do, http=d.status_code)
                    row["viec"].append(rec)
                    continue
                a = self.client.post(f"/gw3/tasks/{v['task_id']}/accept", headers=_bearer(tok),
                                     json={"worker_id": k.worker_id, "fence": v["fence"]})
                rec.update(quyet_dinh="nhan", http_nhan=a.status_code)
                if a.status_code != 200:
                    row["viec"].append(rec)
                    continue
                self.dang_chay[k.worker_id] += 1
                try:
                    p = v.get("payload") or {}
                    out = self.xu_ly[v["kind"]](p.get("params") or {}, int(p.get("seed", 0)))
                    dung = int(out.pop("token_dung", rec["token_can"]) or 0)
                    body = {"worker_id": k.worker_id, "fence": v["fence"], "result": {"outputs": out}}
                except Exception as e:                  # lỗi xử lý: nộp lỗi để Gateway xếp lại theo luật lượt thử
                    dung = 0
                    body = {"worker_id": k.worker_id, "fence": v["fence"], "error": type(e).__name__}
                finally:
                    self.dang_chay[k.worker_id] -= 1
                self.ngan_sach.ghi(k.si_ai, dung)
                n = self.client.post(f"/gw3/tasks/{v['task_id']}/result", headers=_bearer(tok), json=body)
                rec.update(http_nop=n.status_code, token_dung=dung, trang_thai=_js(n).get("status"))
                row["viec"].append(rec)
        return ev


def main(argv: list[str] | None = None) -> int:
    """python -m cfpq.gw3.thuong_truc cau-hinh.json [--so-luot N] [--chu-ky-s S]
    CHỈ quan_sat: đo máy và in Evidence JSON, không gọi mạng (mã nguồn cfpq không chứa client mạng). Chế độ nhan_viec
    cần một trình chạy riêng truyền client vào ThuongTruc, sau khi 87783 kiểm và Human Governance bật riêng."""
    import argparse
    ap = argparse.ArgumentParser(prog="cfpq.gw3.thuong_truc")
    ap.add_argument("cau_hinh")
    ap.add_argument("--chu-ky-s", type=float, default=0.0)
    ap.add_argument("--so-luot", type=int, default=1)
    a = ap.parse_args(argv)
    cfg = doc_cau_hinh(json.loads(pathlib.Path(a.cau_hinh).read_text(encoding="utf-8-sig")))
    tt = ThuongTruc(cfg, None, env={})          # env rỗng: không bao giờ nhận việc từ dòng lệnh này
    for i in range(max(1, min(a.so_luot, 1000))):
        print(json.dumps(tt.luot(), ensure_ascii=False))
        if i + 1 < a.so_luot and a.chu_ky_s > 0:
            time.sleep(a.chu_ky_s)
    return 0


if __name__ == "__main__":
    sys.exit(main())
