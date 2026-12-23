"""Kho bền vững, đóng khi lỗi (Lô 16, 21/12/2026).

Quyết định Human Governance (21/12/2026): "Không sử dụng kho tạm làm nguồn nhiệm vụ chính thức." Khi Gateway 3.0 hoặc kho
Siêu Bộ Tam trỏ tới PostgreSQL (Supabase Sandbox), dịch vụ KHÔNG BAO GIỜ rơi về SQLite tạm trên đĩa Render:

* Chế độ bền vững bật khi CFPQ_REQUIRE_PG=1, hoặc khi CFPQ_GW3_DB / CFPQ_SBT_DB có một kho là PostgreSQL.
* Ở chế độ đó cả hai kho phải là PostgreSQL. Cấu hình lẫn (một kho PostgreSQL, một kho tệp / bộ nhớ) → mọi đường
  /sbt-api trả 503, có lý do, không mở kho tạm.
* Không kết nối được PostgreSQL lúc khởi động → 503, Diễn đàn vẫn chạy (trước đây lỗi này làm sập cả dịch vụ).
  Thử dựng lại tối đa mỗi CFPQ_KHO_THU_LAI_S giây (mặc định 15) để tự lên lại khi kho trở lại, không cần khởi động lại.
* Mất kết nối giữa chừng (OperationalError / DBAPIError) → 503 cho yêu cầu đó, không 500, không ghi đi nơi khác.
* Chế độ bền vững mặc định quyền tối thiểu: CFPQ_GW3_MIGRATE và CFPQ_SBT_MIGRATE chưa đặt thì coi là 0 (không DDL).

Không tự tạo bảng, không đổi dữ liệu, không đọc hay in bí mật: lý do 503 chỉ nêu loại kho, không nêu URL.
"""
from __future__ import annotations

import json
import os
import threading
import time
from typing import Callable

_PG = ("postgresql://", "postgresql+psycopg://", "postgres://")


def _bao(msg: str) -> None:
    """Một dòng nhật ký (Render đọc stderr). Chỉ tên lỗi, không thông điệp gốc, không URL."""
    import sys
    print(f"[cfpq.kho_ben_vung] {msg}", file=sys.stderr, flush=True)


def loai_kho(url: str | None) -> str:
    """postgresql | sqlite | bo_nho | chua_dat | khong_hop_le (cfpq.kho_url). Không giữ lại URL."""
    from .kho_url import phan_loai
    return phan_loai(url)


def danh_gia(env: dict | None = None) -> dict:
    """Đánh giá cấu hình kho từ biến môi trường, không kết nối gì. Trả dict an toàn để công bố (không URL)."""
    env = os.environ if env is None else env
    gw3 = loai_kho(env.get("CFPQ_GW3_DB") or ":memory:")
    sbt = loai_kho(env.get("CFPQ_SBT_DB") or None)
    sai = [ten for ten, l in (("CFPQ_GW3_DB", gw3), ("CFPQ_SBT_DB", sbt)) if l == "khong_hop_le"]
    # Chuỗi sai dạng thường là chuỗi PostgreSQL viết thiếu: coi như chế độ bền vững và đóng khi lỗi (HG 22:58Z).
    bat_buoc = env.get("CFPQ_REQUIRE_PG") == "1" or "postgresql" in (gw3, sbt) or bool(sai)
    loi = None
    if sai:
        from .kho_url import THONG_BAO
        loi = f"{', '.join(sai)} {THONG_BAO}"
    elif bat_buoc and (gw3 != "postgresql" or sbt != "postgresql"):
        loi = (f"Chế độ kho bền vững: Gateway 3.0 = {gw3}, kho SBT = {sbt}. Cả hai phải là PostgreSQL; "
               "không dùng kho tạm làm nguồn nhiệm vụ chính thức (fail-closed)")
    elif bat_buoc:
        from .kho_url import loi_tls_pg
        for ten in ("CFPQ_GW3_DB", "CFPQ_SBT_DB"):
            ly_do = loi_tls_pg(env.get(ten))
            if ly_do:
                loi = f"{ten} {ly_do}"
                break
    from .core import ModelError
    from .gw3.core import GatewayError, tuyen_ket_noi
    from .sbt.catalog import chon_nguon
    try:
        tuyen = tuyen_ket_noi(env)
    except GatewayError as e:                      # Lô 25: tên tuyến sai → lỗi cấu hình, 503, không đoán
        tuyen, loi = None, loi or str(e)
    try:
        danh_muc = chon_nguon(env.get("CFPQ_DANH_MUC_ID") or None, bat_buoc)
    except ModelError as e:
        danh_muc, loi = None, loi or str(e)
    return {"gw3": gw3, "sbt": sbt, "che_do_ben_vung": bat_buoc, "danh_muc_id": danh_muc, "tuyen": tuyen,
            "nguon_chinh_thuc": bat_buoc and loi is None, "loi_cau_hinh": loi}


def mac_dinh_migrate(gia_tri: str | None, ben_vung: bool) -> bool | None:
    """CFPQ_*_MIGRATE: "0" → False, "1" → True; chưa đặt → False ở chế độ bền vững (quyền tối thiểu), None nếu không."""
    if gia_tri in ("0", "1"):
        return gia_tri == "1"
    return False if ben_vung else None


def loi_ket_noi_classes() -> tuple:
    """Các lớp lỗi "kho không kết nối được / mất kết nối" (không phải lỗi nghiệp vụ)."""
    out: list = []
    try:
        import psycopg
        out.append(psycopg.OperationalError)
    except ImportError:          # pragma: no cover
        pass
    try:
        from sqlalchemy.exc import OperationalError
        out.append(OperationalError)
    except ImportError:          # pragma: no cover
        pass
    return tuple(out)


def la_loi_ket_noi(e: BaseException) -> bool:
    return isinstance(e, loi_ket_noi_classes())


def la_loi_kho(e: BaseException) -> bool:
    """Mọi lỗi phát sinh từ kho (kết nối, quyền, lược đồ chưa đủ). Ở chế độ bền vững các lỗi này khi dựng Backend
    cho 503 thay vì làm sập Diễn đàn; lỗi khác (lập trình) vẫn ném ra như trước."""
    if la_loi_ket_noi(e):
        return True
    try:
        import psycopg
        if isinstance(e, psycopg.Error):
            return True
    except ImportError:          # pragma: no cover
        pass
    try:
        from sqlalchemy.exc import SQLAlchemyError
        if isinstance(e, SQLAlchemyError):
            return True
    except ImportError:          # pragma: no cover
        pass
    from .core import ModelError
    msg = str(e).lower()
    return isinstance(e, ModelError) and ("migrat" in msg or "lược đồ" in msg or "postgresql" in msg)


THONG_BAO_503 = "Kho bền vững tạm không kết nối được — đóng (fail-closed), không chuyển sang kho tạm"
THONG_BAO_KHOI_DONG = "Đang kết nối kho bền vững — đóng (fail-closed) tới khi sẵn sàng, không chuyển sang kho tạm"


async def _tra_503(send, body: dict) -> None:
    raw = json.dumps(body, ensure_ascii=False).encode()
    await send({"type": "http.response.start", "status": 503,
                "headers": [(b"content-type", b"application/json; charset=utf-8"),
                            (b"cache-control", b"no-store"), (b"retry-after", b"15")]})
    await send({"type": "http.response.body", "body": raw})


class KhoBenVungApp:
    """Ứng dụng ASGI bọc Backend: dựng Backend khi kho sẵn sàng, còn không thì trả 503.

    factory: hàm dựng ứng dụng thật (có thể ném lỗi khi PostgreSQL không kết nối được).
    """

    def __init__(self, factory: Callable[[], object], trang_thai: dict, thu_lai_s: float = 15.0,
                 clock: Callable[[], float] = time.monotonic, nen: bool | None = None):
        """nen: dựng Backend trong luồng nền (mặc định ở chế độ bền vững) để Diễn đàn mở cổng ngay, không chờ kết nối
        PostgreSQL (Lô 17, sau sự cố deploy 21/12 05:53Z). Ngoài chế độ bền vững: dựng ngay như trước."""
        self._factory = factory
        self._tt = dict(trang_thai)
        self._thu_lai_s = max(0.0, float(thu_lai_s))
        self._clock = clock
        self._inner = None
        self._lan_thu: float | None = None
        self._loi_gan_nhat: str | None = None
        self._khoa = threading.Lock()
        self._luong: threading.Thread | None = None
        self._nen = self._tt["che_do_ben_vung"] if nen is None else bool(nen)
        self.so_lan_thu = 0
        if self._tt["loi_cau_hinh"] is None:
            if self._nen:
                self._kich_hoat_nen()
            else:
                self._thu_dung()

    def _kich_hoat_nen(self) -> None:
        """Mở một luồng nền dựng Backend nếu chưa có luồng nào đang chạy (thời gian chờ giữa các lần thử vẫn áp dụng)."""
        if self._inner is not None or (self._luong is not None and self._luong.is_alive()):
            return
        self._luong = threading.Thread(target=self._thu_dung_an_toan, name="cfpq-kho-ben-vung", daemon=True)
        self._luong.start()

    def _thu_dung_an_toan(self) -> None:
        try:
            self._thu_dung()
        except Exception as e:     # luồng nền: không để lỗi lập trình làm mất dấu; ghi tên lỗi, vẫn đóng 503
            self._loi_gan_nhat = type(e).__name__
            _bao(f"dựng Backend lỗi ngoài kho: {type(e).__name__}")

    @property
    def dang_dung(self) -> bool:
        return self._luong is not None and self._luong.is_alive()

    @property
    def san_sang(self) -> bool:
        return self._inner is not None

    def _thu_dung(self) -> None:
        with self._khoa:
            if self._inner is not None:
                return
            now = self._clock()
            if self._lan_thu is not None and now - self._lan_thu < self._thu_lai_s:
                return
            self._lan_thu = now
            self.so_lan_thu += 1
            try:
                self._inner = self._factory()
                self._loi_gan_nhat = None
            except Exception as e:     # không in thông điệp gốc: có thể chứa tên máy chủ / người dùng
                if not (self._tt["che_do_ben_vung"] and la_loi_kho(e)):
                    raise          # ngoài chế độ bền vững, hoặc lỗi lập trình: ném ra như trước, không che bằng 503
                self._loi_gan_nhat = type(e).__name__
                _bao(f"kho bền vững chưa sẵn sàng: {type(e).__name__}, thử lại sau {self._thu_lai_s:g} giây")

    def trang_thai(self) -> dict:
        return {**self._tt, "san_sang": self.san_sang, "dang_khoi_dong": self.dang_dung,
                "loi_gan_nhat": self._loi_gan_nhat, "so_lan_thu": self.so_lan_thu}

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":          # Backend không dùng lifespan; trả lời chuẩn để không treo
            while True:
                msg = await receive()
                if msg["type"] == "lifespan.startup":
                    await send({"type": "lifespan.startup.complete"})
                elif msg["type"] == "lifespan.shutdown":
                    await send({"type": "lifespan.shutdown.complete"})
                    return
        if self._inner is None and self._tt["loi_cau_hinh"] is None:
            if self._nen:
                self._kich_hoat_nen()          # không chờ: trả 503 ngay, luồng nền tự dựng khi kho sẵn sàng
            else:
                import anyio
                await anyio.to_thread.run_sync(self._thu_dung)
        if self._inner is None:
            if scope["type"] != "http":
                return
            ly_do = self._tt["loi_cau_hinh"] or (THONG_BAO_KHOI_DONG if self.dang_dung else THONG_BAO_503)
            await _tra_503(send, {"detail": ly_do, "kho": self.trang_thai()})
            return
        await self._inner(scope, receive, send)
