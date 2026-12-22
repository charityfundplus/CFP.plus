"""Mô hình cấu trúc: 1 Siêu Bộ Tam • 1 Team Siêu Bộ Tam • 1 Tổng Team 111 Siêu Bộ Tam.

Nguyên tắc: 1 ID Số = 1 Siêu Bộ Tam = 1 Team chủ nhà = 1 Link Mẫu = 1 Website.
Ba nhánh NGANG QUYỀN: 6789 ⚛️ Siêu Lượng Tử • 6788 🤖 Siêu Trí Tuệ • 6776 ⚙️ Siêu Phần Mềm.
Quyết định chung của Siêu Bộ Tam cần đủ 3/3 nhánh đồng ý; không nhánh nào có quyền phủ quyết riêng hay ưu tiên.
Mô hình KHÔNG cấp ID: mọi ID phải có sẵn trong danh mục ID hiện hữu (xem existing_ids.py).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..core import ModelError

BRANCHES = {"6789": "Siêu Lượng Tử ⚛️", "6788": "Siêu Trí Tuệ 🤖", "6776": "Siêu Phần Mềm ⚙️"}
# 5 Nhóm theo cấu trúc HUB 69 (D • V là Nhóm điều phối tổng, không gắn Chương)
CHAPTER_GROUP = {"0": "000", "1": "135", "3": "135", "5": "135", "2": "246", "4": "246", "6": "246",
                 "7": "789", "8": "789", "9": "789"}
CHAPTERS = {"0": "Không Gian", "1": "Sự Sống", "2": "Con Người", "3": "Ba Quỹ", "4": "Tôn Giáo",
            "5": "Cộng Đồng Chi Hội", "6": "Siêu Bộ Tam", "7": "Doanh Nghiệp", "8": "Tổ Chức", "9": "Quốc Gia"}
TONG_TEAM_SIZE = 111
LINK_BASE = "https://cfp.plus/"
_ID = re.compile(r"^[0-9]{1,256}$")


# Vị trí theo quyết định Human Governance 21/12/2026 05:48Z, đã ghi Registry 9397 (dòng 143 và ô E41, 87783 kiểm 22:56Z),
# KHÔNG suy từ chữ số đầu: 505 là Trung Tâm Tổng Điều Phối thuộc Nhóm D • V, không thuộc Chương nào; 58 đặc cách xuyên
# suốt 5 Nhóm • 10 Chương (không gắn riêng Chương hay Nhóm nào). ID khác giữ cách định vị theo chữ số đầu như trước.
VI_TRI_HG = {"505": {"chuong": None, "nhom": "D • V", "dac_cach": False},
             "58": {"chuong": None, "nhom": None, "dac_cach": True}}


def vi_tri(i: str) -> dict:
    """{"chuong", "nhom", "dac_cach"} của một ID Số: theo quyết định HG nếu có, còn lại theo chữ số đầu."""
    check_id(i)
    if i in VI_TRI_HG:
        return dict(VI_TRI_HG[i])
    return {"chuong": i[0], "nhom": CHAPTER_GROUP[i[0]], "dac_cach": False}


def phu_theo_registry(ids) -> dict:
    """Đếm phủ theo vị trí Registry (vi_tri): Chương và Nhóm; 505 tính vào Nhóm "D • V" và ô "khong_chuong",
    58 vào ô "dac_cach". Bổ sung bên cạnh cách đếm theo chữ số đầu (giữ nguyên để đối chiếu)."""
    ch = {c: 0 for c in CHAPTERS}
    ch["khong_chuong"] = 0
    gr = {g: 0 for g in sorted(set(CHAPTER_GROUP.values()))}
    gr["D • V"] = 0
    gr["dac_cach"] = 0
    for i in ids:
        v = vi_tri(i)
        ch[v["chuong"] if v["chuong"] is not None else "khong_chuong"] += 1
        gr["dac_cach" if v["dac_cach"] else v["nhom"]] += 1
    return {"by_chapter": ch, "by_group": gr}


def check_id(x: str, what: str = "ID") -> str:
    if not isinstance(x, str) or not _ID.match(x):
        raise ModelError(f"{what} không hợp lệ: {x!r} (chuỗi chữ số, giữ số 0 đầu)")
    return x


@dataclass(frozen=True)
class Member:
    agent: str           # nhãn tác nhân (vd "Codex 1", "466 • Gemini"); không phải ID mới
    role: str            # vai trò trong nhánh


@dataclass(frozen=True)
class SieuBoTam:
    id: str
    branches: dict[str, str]             # mã nhánh → tác nhân dẫn dắt nhánh
    host_team: str = ""                  # Team chủ nhà; mặc định chính ID này (1 ID = 1 Team chủ nhà)
    link_mau: str = ""
    website: str = ""

    def __post_init__(self):
        check_id(self.id, "ID Siêu Bộ Tam")
        if not self.host_team:
            object.__setattr__(self, "host_team", self.id)
        check_id(self.host_team, "ID Team chủ nhà")
        if set(self.branches) != set(BRANCHES):
            raise ModelError(f"Siêu Bộ Tam {self.id} phải có đủ 3 nhánh {sorted(BRANCHES)}")
        if any(not v for v in self.branches.values()):
            raise ModelError(f"Siêu Bộ Tam {self.id}: mỗi nhánh phải có tác nhân dẫn dắt")
        if not self.link_mau:
            object.__setattr__(self, "link_mau", LINK_BASE + self.id)
        if not self.website:
            object.__setattr__(self, "website", LINK_BASE + self.id)

    @property
    def chapter(self) -> str:
        return self.id[0]

    @property
    def group(self) -> str:
        return CHAPTER_GROUP[self.id[0]]

    def decide(self, votes: dict[str, bool]) -> bool:
        """Quyết định ngang quyền: thông qua khi và chỉ khi cả 3 nhánh đồng ý. Thiếu phiếu = không thông qua."""
        if set(votes) - set(BRANCHES):
            raise ModelError("Phiếu từ nhánh không thuộc Siêu Bộ Tam")
        return all(votes.get(b, False) for b in BRANCHES)


@dataclass
class TeamSieuBoTam:
    """Team trong Team: một Siêu Bộ Tam + Team SBT hỗ trợ chuyên sâu cho từng nhánh."""
    sbt: SieuBoTam
    support: dict[str, list[Member]] = field(default_factory=dict)

    def validate(self, balance: bool = True) -> None:
        """balance=True cho Team gốc (ngang quyền); Team nhiệm vụ gọi balance=False: không giới hạn cứng số lượng."""
        if set(self.support) != set(BRANCHES):
            raise ModelError(f"Team {self.sbt.id}: mỗi nhánh 6789/6788/6776 phải có Team SBT hỗ trợ")
        for b, ms in self.support.items():
            if not ms:
                raise ModelError(f"Team {self.sbt.id}: nhánh {b} chưa có thành viên hỗ trợ")
            agents = [m.agent for m in ms]
            if len(agents) != len(set(agents)):
                raise ModelError(f"Team {self.sbt.id}: trùng tác nhân trong nhánh {b}")
        # một tác nhân chỉ thuộc một nhánh (87783 G10): không ở hỗ trợ của hai nhánh, không là người dẫn dắt nhánh khác
        seen: dict[str, str] = {}
        for b, ms in self.support.items():
            for m in ms:
                if m.agent in seen and seen[m.agent] != b:
                    raise ModelError(f"Team {self.sbt.id}: {m.agent} nằm ở cả nhánh {seen[m.agent]} và {b} "
                                     "(một tác nhân chỉ thuộc một nhánh)")
                seen[m.agent] = b
                other = [x for x, lead in self.sbt.branches.items() if lead == m.agent and x != b]
                if other:
                    raise ModelError(f"Team {self.sbt.id}: {m.agent} là người dẫn dắt nhánh {other[0]}, "
                                     f"không vào hỗ trợ nhánh {b} (một tác nhân chỉ thuộc một nhánh)")
        # ngang quyền: không nhánh nào có số thành viên gấp quá 3 lần nhánh nhỏ nhất (chỉ Team gốc)
        sizes = [len(v) for v in self.support.values()]
        if balance and max(sizes) > 3 * min(sizes):
            raise ModelError(f"Team {self.sbt.id}: mất cân bằng nhánh {sizes} (ngang quyền)")


@dataclass
class TongTeam:
    name: str
    host_team: str
    teams: list[TeamSieuBoTam]

    def validate(self, existing_ids: set[str] | None = None) -> None:
        from .invariants import check_registry
        check_id(self.host_team, "ID chủ nhà Tổng Team")
        if len(self.teams) != TONG_TEAM_SIZE:
            raise ModelError(f"Tổng Team phải có đúng {TONG_TEAM_SIZE} Siêu Bộ Tam, hiện có {len(self.teams)}")
        for t in self.teams:
            t.validate()
        errs = check_registry([t.sbt for t in self.teams], existing_ids)
        if errs:
            raise ModelError(f"Tổng Team vi phạm {len(errs)} bất biến: {errs[:5]}")

    def coverage(self) -> dict:
        ch = {c: 0 for c in CHAPTERS}
        gr = {g: 0 for g in sorted(set(CHAPTER_GROUP.values()))}
        for t in self.teams:
            ch[t.sbt.chapter] += 1
            gr[t.sbt.group] += 1
        return {"by_chapter": ch, "by_group": gr, "theo_registry": phu_theo_registry([t.sbt.id for t in self.teams])}


def spawn_mission_team(team: TeamSieuBoTam, mission: str, needs: dict[str, int]) -> TeamSieuBoTam:
    """Nhân bản theo nhiệm vụ: thêm thành viên hỗ trợ gắn nhãn nhiệm vụ vào nhánh cần, KHÔNG cấp ID mới.

    Ba nhánh ngang quyền: nhánh nào cũng nhân bản được, theo nhiệm vụ, chuyên môn và năng lực thực tế.
    Chỉ thị P6 (18/12/2026): KHÔNG giới hạn cứng số lượng Team hỗ trợ → không trần, không tỷ lệ; vẫn đủ 3 nhánh.
    Bản lưu bền có lịch sử: `SbtStore.clone_mission` / `set_mission_team`. Trả về Team mới; Team gốc giữ nguyên.
    """
    if not mission.strip() or set(needs) - set(BRANCHES) or any(n < 0 for n in needs.values()):
        raise ModelError("Nhiệm vụ hoặc nhu cầu nhân bản không hợp lệ")
    sup = {b: list(ms) for b, ms in team.support.items()}
    for b, n in needs.items():
        base = len(sup.get(b, []))
        sup.setdefault(b, []).extend(Member(f"{b}-{mission}-{base + k + 1}", f"nhân bản cho nhiệm vụ {mission}")
                                     for k in range(n))
    out = TeamSieuBoTam(team.sbt, sup)
    out.validate(balance=False)
    return out
