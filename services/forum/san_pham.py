"""Công thức HUB 69 trong mã: một cấu hình theo ID → Website • App • endpoint Backend • Module.

Theo /mnt/project-files/sieu-bo-tam/CONG_THUC_ARTIFACT_HUB69.md v2 (ĐỀ XUẤT, Mẫu Gốc HUB 69 chưa được HG duyệt) và
chỉ thị HG 21/12/2026 01:40Z mục 4, 01:42Z mục 1, 6, 7. Chỉ đọc: mọi giá trị lấy từ Registry, danh mục trang đã
xuất bản và danh sách 146 ID đủ điều kiện chủ nhà; trường không có nguồn = None (hiển thị "chờ nguồn").
Không cấp ID, không tự đặt số liệu, không tạo trang hay dữ liệu thứ hai: bốn đầu ra dùng chung một cấu hình.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
from pathlib import Path

from services.forum.registry import CHAPTERS

CHO_NGUON = "chờ nguồn"
CHUA_PHAN_CONG = "chưa phân công (chờ Human Governance)"
# Ba nhánh ngang nhau của mỗi Siêu Bộ Tam; người phụ trách từng nhánh chưa có nguồn → None.
NHANH = (("6789", "⚛ Siêu Lượng Tử"), ("6788", "🤖 Siêu Trí Tuệ"), ("6776", "⚙ Siêu Phần Mềm"))
# 10 Link Con của Văn Phòng, cùng thứ tự với cfpq/sbt/office.py LINK_CON (0–9); test kiểm hai bên khớp.
LINK_CON = ("Nâng Cấp • Cập Nhật • Phát Triển", "Tri Thức • Giáo Trình • Thư Viện", "Tìm Kiếm • Nguồn Thông Tin",
            "Nghiên Cứu • Học Hỏi", "Công Cụ • Phần Mềm • API", "Công Việc • Nhiệm Vụ • Điều Phối",
            "Thực Hành • Kiểm Thử", "Kiểm Tra Chéo • An Toàn • Evidence", "Thành Quả • Sản Phẩm • Báo Cáo",
            "Phối Hợp • Diễn Đàn • Hỗ Trợ")
MODULES = ("dinh-danh", "ba-nhanh", "link-con", "phat-hanh")
# Trang có tên (không phải ID). Chỉ 505 có ID Số; các trang còn lại không có ID và không được cấp ID.
TRANG_CO_TEN = {"trung-tam-tong-dieu-phoi": "505", "bo-tam-co-dong": None, "tong-team-111": None,
                "team-ngay-366": None, "nen-1110": None, "van-phong-146": None}
# ID đặc cách theo quyết định Human Governance: không suy Nhóm/Chương theo chữ số đầu.
# 58: HG 21/12/2026 05:48Z mục 1, phương án A (87783 06:39Z: khối Định danh của /58/ không được ghi Nhóm 135 • Chương 5).
DAC_CACH = {"58": "Đặc cách xuyên suốt 5 Nhóm • 10 Chương (Human Governance 21/12/2026)"}
# ID thuộc một Nhóm theo quyết định Human Governance, không thuộc Chương theo chữ số đầu.
# 505: Trung Tâm Tổng Điều Phối, Nhóm D • V, không thuộc Chương 5 (HG 20/12/2026 22:24Z, 21/12/2026 07:57Z mục 5).
NHOM_HG = {"505": "D • V • Trung Tâm Tổng Điều Phối toàn hệ sinh thái (Human Governance 21/12/2026)"}
_TITLE = re.compile(r"<title>(.*?)</title>", re.S | re.I)
_GROUP = re.compile(r'data-group="([^"]+)"')


class SanPham:
    def __init__(self, registry, catalog, site_root: Path, hosts: list[str]):
        self.registry, self.catalog, self.root, self.hosts = registry, catalog, Path(site_root), set(hosts)

    # ---------- khoá: ID số đã có trang hoặc trong Registry, hoặc tên trang có trong TRANG_CO_TEN ----------
    def khoa(self, key: str) -> tuple[str | None, str | None]:
        """Trả (id, slug). KeyError nếu khoá không có nguồn (không tự cấp ID)."""
        if key in TRANG_CO_TEN:
            return TRANG_CO_TEN[key], key
        if re.fullmatch(r"[0-9]{1,32}", key):
            slug = next((s for s, i in TRANG_CO_TEN.items() if i == key), None)
            if slug or key in self.catalog.items or self.registry.get(key) is not None:
                return key, slug
        raise KeyError(key)

    def _trang(self, cid: str | None, slug: str | None) -> Path | None:
        f = self.root / (slug or cid or "") / "index.html"
        return f if (slug or cid) and f.is_file() else None

    def _nhom(self, chuong: str | None) -> str | None:
        f = self._trang(chuong, None) if chuong else None
        m = _GROUP.search(f.read_text(encoding="utf-8")) if f else None
        return m.group(1) if m else None   # nhóm do trang Chương ghi theo Registry 1.558; không có thì chờ nguồn

    def cau_hinh(self, key: str) -> dict:
        cid, slug = self.khoa(key)
        key = cid or slug          # một cấu hình cho một sản phẩm: /505/ và /trung-tam-tong-dieu-phoi/ là một
        ent = self.registry.get(cid) if cid else None
        item = self.catalog.items.get(cid) if cid else None
        trang = self._trang(cid, slug)
        tieu_de = None
        if trang is not None:
            m = _TITLE.search(trang.read_text(encoding="utf-8"))
            tieu_de = html.unescape(m.group(1)).strip() if m else None
        chuong = cid[0] if cid else None
        route = f"/{cid}/" if cid else f"/{slug}/"
        cfg = {
            "khoa": key, "id": cid, "slug": slug,
            "title": (item or {}).get("title") or tieu_de or (ent.name if ent else None),
            "parent_id": ent.parent_id if ent else (item or {}).get("parent_id"),
            # Trang có tên (kể cả 505) không suy nhóm theo chữ số đầu: thẻ D & V trỏ /505/ theo HG 20/12 23:47Z.
            "nhom": None if slug else self._nhom(chuong), "chuong": chuong, "ten_chuong": CHAPTERS.get(chuong) if chuong else None,
            "dac_cach": DAC_CACH.get(cid) if cid else None,
            "nhom_hg": NHOM_HG.get(cid) if cid else None,
            "team_chu_nha": cid if cid in self.hosts else None,
            # Nhánh có trang ID theo Registry (6789/6788/6776, HG 05:22Z) thì dẫn tới trang đó; người phụ trách từng nhánh
            # của SBT này chưa được Human Governance phân công → None (hiển thị "chưa phân công", không phải thiếu nguồn).
            "nhanh": {k: {"ten": t, "trang": f"/{k}/" if self._trang(k, None) else None, "phu_trach": None}
                      for k, t in NHANH},
            # Link Con chỉ trỏ ID con khi ID đó có trong Registry VÀ đã có trang (không dẫn tới trang 404).
            "link_con": [{"so": n, "ten": t, "id_con": (f"{cid}{n}" if cid and self.registry.get(f"{cid}{n}")
                                                          and self._trang(f"{cid}{n}", None) else None)}
                         for n, t in enumerate(LINK_CON)],
            "link_mau": f"/_internal/linkmau/{cid}/" if cid and item else None,
            "nguon_du_lieu": [s for s, ok in (("registry", ent is not None), ("trang_da_xuat_ban", trang is not None),
                                               ("danh_sach_146_chu_nha", cid in self.hosts)) if ok],
            "trang_thai_noi_dung": "co_trang" if trang else CHO_NGUON,
            "trang_thai_review": "CHO_87783", "trang_thai_governance": "CHO_HG_DUYET_MAU_GOC_HUB69", "live": False,
            "dau_ra": {"website": route, "app_manifest": f"/api/san-pham/{key}/manifest.webmanifest",
                       "endpoint": f"/api/san-pham/{key}",
                       "module": {m: f"/api/san-pham/{key}/module/{m}" for m in MODULES}},
        }
        if cfg["dac_cach"]:
            cfg["nhom"] = cfg["chuong"] = cfg["ten_chuong"] = None   # đặc cách: không gán một Nhóm/Chương theo chữ số
        if cfg["nhom_hg"]:
            cfg["nhom"] = cfg["nhom_hg"]
            cfg["chuong"] = cfg["ten_chuong"] = None                   # không suy Chương theo chữ số đầu
        cfg["phien_ban"] = "sha256:" + hashlib.sha256(
            json.dumps(cfg, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
        return cfg

    # ---------- App: manifest cài được, cùng trang Website, không dữ liệu riêng ----------
    def manifest(self, key: str) -> dict:
        c = self.cau_hinh(key)  # khoá theo cấu hình chuẩn (ID nếu có)
        ten = c["title"] or (c["id"] or c["slug"])
        return {"name": f"{ten} • CFP+ Sandbox", "short_name": (c["id"] or c["slug"])[:12],
                "start_url": c["dau_ra"]["website"], "scope": c["dau_ra"]["website"], "display": "standalone",
                "lang": "vi", "description": "Sandbox • PRODUCTION NO GO • cùng cấu hình theo ID với Website",
                "cfp_cau_hinh": c["dau_ra"]["endpoint"], "cfp_phien_ban": c["phien_ban"]}

    # ---------- Module: khối giao diện dùng lại, chỉ nhận cấu hình, thoát ký tự mọi giá trị ----------
    def module(self, key: str, ten: str) -> str:
        if ten not in MODULES:
            raise KeyError(ten)
        return ve_module(ten, self.cau_hinh(key))


def _v(x) -> str:
    return html.escape(CHO_NGUON if x in (None, "") else str(x))


def ve_module(ten: str, c: dict) -> str:
    if ten == "dinh-danh":
        if c.get("dac_cach"):
            vi_tri = (("Vị trí", c["dac_cach"]),)
        elif c.get("nhom_hg"):
            vi_tri = (("Nhóm", c["nhom_hg"]),)
        else:
            vi_tri = (("Nhóm", c["nhom"]), ("Chương", f'{c["chuong"]} • {c["ten_chuong"]}' if c["chuong"] else None))
        hang = (("ID Số", c["id"]), ("Tên", c["title"]), ("Parent ID", c["parent_id"])) + vi_tri + (
                ("Team chủ nhà", c["team_chu_nha"]),)
        body = "".join(f"<dt>{html.escape(k)}</dt><dd>{_v(v)}</dd>" for k, v in hang)
        return f'<section class="section hub69-mod" data-module="dinh-danh"><h2>Định danh</h2><dl>{body}</dl></section>'
    if ten == "ba-nhanh":
        def _nhanh(k: str, v: dict) -> str:
            ten_nhanh = f"{html.escape(k)} {html.escape(v['ten'])}"
            if v.get("trang"):
                ten_nhanh = f'<a href="{html.escape(v["trang"])}">{ten_nhanh}</a>'
            pt = html.escape(v["phu_trach"]) if v["phu_trach"] else CHUA_PHAN_CONG
            return f'<li data-nhanh="{html.escape(k)}">{ten_nhanh} • người phụ trách: {pt}</li>'
        li = "".join(_nhanh(k, v) for k, v in c["nhanh"].items())
        return f'<section class="section hub69-mod" data-module="ba-nhanh"><h2>Ba nhánh</h2><ul>{li}</ul></section>'
    if ten == "link-con":
        li = "".join(f'<li data-so="{x["so"]}">{x["so"]} • {html.escape(x["ten"])}'
                     + (f' • <a href="/{html.escape(x["id_con"])}/">{html.escape(x["id_con"])}</a>' if x["id_con"] else "")
                     + "</li>" for x in c["link_con"])
        return f'<section class="section hub69-mod" data-module="link-con"><h2>10 Link Con</h2><ol start="0">{li}</ol></section>'
    # phat-hanh
    hang = (("Đường dẫn", c["dau_ra"]["website"]), ("Phiên bản cấu hình", c["phien_ban"]),
            ("Review", c["trang_thai_review"]), ("Governance", c["trang_thai_governance"]), ("LIVE", "NO"))
    body = "".join(f"<dt>{html.escape(k)}</dt><dd>{_v(v)}</dd>" for k, v in hang)
    return f'<section class="section hub69-mod" data-module="phat-hanh"><h2>Phát hành</h2><dl>{body}</dl></section>'


def khoi_chen(c: dict) -> str:
    """Bốn Module ghép thành một khối chèn vào trang Website hiện có (không viết lại trang)."""
    return ('<div class="hub69-san-pham" data-testid="hub69-san-pham" data-cau-hinh="'
            + html.escape(c["dau_ra"]["endpoint"]) + '" data-phien-ban="' + html.escape(c["phien_ban"]) + '">'
            + "".join(ve_module(m, c) for m in MODULES) + "</div>")


def lo_trinh_duyet(sp: SanPham) -> list[dict]:
    """Bản trình duyệt Mẫu Gốc HUB 69 theo lô: chỉ trang đã có, chưa coi là chuẩn chính thức."""
    lo = [("Lô 1 • 6 trang có tên", list(TRANG_CO_TEN)),
          ("Lô 2 • 10 Chương", [str(i) for i in range(10)]),
          ("Lô 3 • HUB 69 và 10 Chương gộp", ["69", "0123456789"])]
    out = []
    for i, (ten, keys) in enumerate(lo, 1):
        rows = []
        for k in keys:
            try:
                c = sp.cau_hinh(k)
            except KeyError:
                continue
            rows.append({"khoa": k, "website": c["dau_ra"]["website"], "phien_ban": c["phien_ban"],
                         "thieu": [f for f in ("title", "nhom", "team_chu_nha", "link_mau") if c[f] is None]})
        out.append({"lo": i, "ten": ten, "trang_thai": "CHO_HG_DUYET", "trang": rows})
    return out
