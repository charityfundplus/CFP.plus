"""Backend lưu trữ Siêu Bộ Tam • Team Siêu Bộ Tam • Tổng Team 111 (SQLAlchemy; SQLite hoặc Postgres).

SANDBOX PRACTICE GO • PRODUCTION NO GO • KHÔNG TỰ ACK • KHÔNG CẤP ID MỚI.

Kế thừa nguyên luật của `model.py` / `invariants.py` (không viết lại): mọi bản ghi được dựng thành `SieuBoTam`,
`TeamSieuBoTam` rồi kiểm bằng `check_registry`. Lớp này thêm phần còn thiếu để thành backend thực tế:
  • lưu bền (SQLite một tệp hoặc Postgres), ràng buộc UNIQUE ở tầng CSDL cho ID / Team chủ nhà / Link Mẫu / Website;
  • danh mục ID chỉ đọc (`id_catalog`) — không có hàm nào thêm ID qua API;
  • Team trong Team: Team gốc của mỗi Siêu Bộ Tam + Team nhiệm vụ nhân bản từ Team gốc hoặc từ nhiệm vụ khác;
  • quyết định ngang quyền: mỗi nhánh tự bỏ phiếu của mình, chỉ thông qua khi đủ 3/3 — kết quả cao nhất là
    PASSED_3_3_CHO_HUMAN_GOVERNANCE, không bao giờ là "đã phê duyệt";
  • đội hình nhân rộng (Tổng Team 111, Team Ngày 366, Dự án gốc 200, Lưới 249×10×10) có sức chứa cố định;
  • nhật ký kiểm toán nối chuỗi băm SHA256, có kiểm tra toàn vẹn.

Không có lệnh DELETE nào trong mã này (không xoá dữ liệu). Thay Team = ghi phiên bản thành viên mới và đánh dấu
bản cũ là `superseded`, vẫn giữ nguyên trong CSDL.
"""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from contextlib import contextmanager
from typing import Callable, Iterator

from sqlalchemy import (Boolean, Float, ForeignKey, ForeignKeyConstraint, Integer, String, Text, UniqueConstraint,
                        create_engine, event, func, select)
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool

from ..core import ModelError, canonical_json
from .invariants import check_registry
from .model import (BRANCHES, CHAPTERS, LINK_BASE, TONG_TEAM_SIZE, Member, SieuBoTam, TeamSieuBoTam, check_id,
                    phu_theo_registry, vi_tri)

GENESIS = "0" * 64
BASE_SCOPE = ""            # phạm vi Team gốc; Team nhiệm vụ dùng mission_key
FORMATIONS = {             # đội hình nhân rộng: loại → (sức chứa, kích thước lưới nếu có)
    "TONG_TEAM_111": (TONG_TEAM_SIZE, None),
    "TEAM_NGAY_366": (366, None),
    "DU_AN_GOC_200": (200, None),
    "LUOI_249x10x10": (249 * 10 * 10, (249, 10, 10)),
}
OUTCOME_OPEN, OUTCOME_PASSED, OUTCOME_REJECTED = "OPEN", "PASSED_3_3_CHO_HUMAN_GOVERNANCE", "REJECTED"


class StoreError(ModelError):
    pass


class NotFound(StoreError):
    pass


class Base(DeclarativeBase):
    pass


class IdCatalog(Base):
    __tablename__ = "sbt_id_catalog"
    id: Mapped[str] = mapped_column(String(256), primary_key=True)
    sources: Mapped[str] = mapped_column(Text)
    has_page: Mapped[bool] = mapped_column(Boolean)
    conflict_range: Mapped[bool] = mapped_column(Boolean)


class Sbt(Base):
    __tablename__ = "sbt"
    id: Mapped[str] = mapped_column(String(256), ForeignKey("sbt_id_catalog.id"), primary_key=True)
    host_team: Mapped[str] = mapped_column(String(256), ForeignKey("sbt_id_catalog.id"), unique=True)
    link_mau: Mapped[str] = mapped_column(String(512), unique=True)
    website: Mapped[str] = mapped_column(String(512), unique=True)
    chapter: Mapped[str | None] = mapped_column(String(1))       # do Human Governance ghi rõ; có thể trống
    status: Mapped[str] = mapped_column(String(64), default="SANDBOX_DRAFT")
    created: Mapped[float] = mapped_column(Float)


class SbtBranch(Base):
    __tablename__ = "sbt_branch"
    sbt_id: Mapped[str] = mapped_column(ForeignKey("sbt.id"), primary_key=True)
    branch: Mapped[str] = mapped_column(String(4), primary_key=True)
    lead: Mapped[str] = mapped_column(String(128))
    __table_args__ = (UniqueConstraint("sbt_id", "lead", name="one_lead_one_branch"),)


class Mission(Base):
    __tablename__ = "sbt_mission"
    mission_key: Mapped[str] = mapped_column(String(36), primary_key=True)   # khoá nội bộ, KHÔNG phải ID Số
    sbt_id: Mapped[str] = mapped_column(ForeignKey("sbt.id"), index=True)
    title: Mapped[str] = mapped_column(String(256))
    cloned_from: Mapped[str] = mapped_column(String(36))                    # "" = Team gốc
    created: Mapped[float] = mapped_column(Float)


class TeamMember(Base):
    __tablename__ = "sbt_member"
    pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sbt_id: Mapped[str] = mapped_column(ForeignKey("sbt.id"), index=True)
    scope: Mapped[str] = mapped_column(String(36))                          # "" Team gốc | mission_key
    version: Mapped[int] = mapped_column(Integer)
    branch: Mapped[str] = mapped_column(String(4))
    agent: Mapped[str] = mapped_column(String(128))
    role: Mapped[str] = mapped_column(String(256))
    superseded: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (UniqueConstraint("sbt_id", "scope", "version", "branch", "agent", name="no_dup_member"),)


class Formation(Base):
    __tablename__ = "sbt_formation"
    kind: Mapped[str] = mapped_column(String(32), primary_key=True)
    host_team: Mapped[str] = mapped_column(String(256), ForeignKey("sbt_id_catalog.id"), primary_key=True)
    name: Mapped[str] = mapped_column(String(256))
    capacity: Mapped[int] = mapped_column(Integer)
    dry_run: Mapped[bool] = mapped_column(Boolean, default=True)
    created: Mapped[float] = mapped_column(Float)


class FormationSlot(Base):
    __tablename__ = "sbt_formation_slot"
    kind: Mapped[str] = mapped_column(String(32), primary_key=True)
    host_team: Mapped[str] = mapped_column(String(256), primary_key=True)
    slot: Mapped[int] = mapped_column(Integer, primary_key=True)
    sbt_id: Mapped[str] = mapped_column(ForeignKey("sbt.id"))
    __table_args__ = (ForeignKeyConstraint(["kind", "host_team"], ["sbt_formation.kind", "sbt_formation.host_team"]),
                      UniqueConstraint("kind", "host_team", "sbt_id", name="one_sbt_once_per_formation"))


class Decision(Base):
    __tablename__ = "sbt_decision"
    decision_key: Mapped[str] = mapped_column(String(36), primary_key=True)
    sbt_id: Mapped[str] = mapped_column(ForeignKey("sbt.id"), index=True)
    subject: Mapped[str] = mapped_column(String(1000))
    outcome: Mapped[str] = mapped_column(String(64), default=OUTCOME_OPEN)
    created: Mapped[float] = mapped_column(Float)


class Vote(Base):
    __tablename__ = "sbt_vote"
    decision_key: Mapped[str] = mapped_column(ForeignKey("sbt_decision.decision_key"), primary_key=True)
    branch: Mapped[str] = mapped_column(String(4), primary_key=True)
    approve: Mapped[bool] = mapped_column(Boolean)
    voter: Mapped[str] = mapped_column(String(128))
    ts: Mapped[float] = mapped_column(Float)


class OfficeEntry(Base):
    """Một mục trong 10 Link Con chức năng của Văn Phòng Làm Việc Siêu Bộ Tam (chỉ thêm, không sửa, không xoá)."""
    __tablename__ = "sbt_office_entry"
    pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sbt_id: Mapped[str] = mapped_column(ForeignKey("sbt.id"), index=True)
    slot: Mapped[int] = mapped_column(Integer)                               # 0–9
    title: Mapped[str] = mapped_column(String(256))
    body: Mapped[str] = mapped_column(Text)
    ref: Mapped[str] = mapped_column(String(512), default="")
    mission_key: Mapped[str] = mapped_column(String(36), default="")
    author: Mapped[str] = mapped_column(String(128))
    author_sbt: Mapped[str] = mapped_column(String(256))
    branch: Mapped[str] = mapped_column(String(4))
    content_sha256: Mapped[str] = mapped_column(String(64))
    review_of: Mapped[int | None] = mapped_column(ForeignKey("sbt_office_entry.pk"), nullable=True)
    verdict: Mapped[str] = mapped_column(String(8), default="")              # PASS | FAIL (chỉ mục kiểm tra chéo)
    supersedes: Mapped[int | None] = mapped_column(ForeignKey("sbt_office_entry.pk"), nullable=True)
    created: Mapped[float] = mapped_column(Float)


class AuditHead(Base):
    __tablename__ = "sbt_audit_head"
    one: Mapped[int] = mapped_column(Integer, primary_key=True)
    hash: Mapped[str] = mapped_column(String(64))


class Audit(Base):
    __tablename__ = "sbt_audit"
    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ts: Mapped[float] = mapped_column(Float)
    event: Mapped[str] = mapped_column(String(64))
    ref: Mapped[str] = mapped_column(String(256))
    actor_branch: Mapped[str] = mapped_column(String(4))
    data: Mapped[str] = mapped_column(Text)
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))


STORE_TABLES = tuple(sorted(Base.metadata.tables))     # bảng của riêng kho SBT (chưa gồm bảng token của agent_auth)


def require_schema(engine: Engine, tables) -> None:
    """PostgreSQL, tài khoản vận hành: không DDL; lược đồ phải có sẵn từ migration owner (scripts/migrate_sbt_pg.py)."""
    from sqlalchemy import inspect as _inspect
    have = set(_inspect(engine).get_table_names())
    miss = [t for t in tables if t not in have]
    if miss:
        raise StoreError(f"Kho SBT trên PostgreSQL thiếu bảng {miss[:5]}: chạy scripts/migrate_sbt_pg.py bằng tài khoản "
                         "owner (tài khoản vận hành không có quyền DDL)")


def make_engine(url: str = "sqlite://") -> Engine:
    from ..kho_url import phan_loai, THONG_BAO
    loai = phan_loai(url)
    if loai == "khong_hop_le" or (loai == "sqlite" and not url.startswith("sqlite:///")):
        raise ModelError("CFPQ_SBT_DB " + THONG_BAO)     # đóng khi lỗi, không in giá trị
    if url.startswith("sqlite"):
        kw = {"connect_args": {"check_same_thread": False}}
        if url in ("sqlite://", "sqlite:///:memory:"):
            kw["poolclass"] = StaticPool
        eng = create_engine(url, **kw)

        @event.listens_for(eng, "connect")
        def _c(dbapi_con, _):            # SQLite: bật khoá ngoại, khoá ghi ngay đầu giao dịch (chuỗi kiểm toán tuần tự)
            dbapi_con.isolation_level = None
            dbapi_con.execute("PRAGMA foreign_keys=ON")

        @event.listens_for(eng, "begin")
        def _b(conn):
            conn.exec_driver_sql("BEGIN IMMEDIATE")
        return eng
    # Lô 17: thời hạn kết nối mặc định như Gateway 3.0; URL tự ghi connect_timeout thì giữ của URL.
    from ..gw3.core import TUYEN, pg_connect_timeout, ten_ket_noi, tuyen_ket_noi
    ca: dict = {} if "connect_timeout" in url else {"connect_timeout": pg_connect_timeout()}
    if "application_name" not in url:
        ca["application_name"] = ten_ket_noi("sbt")
    # Lô 25: pool mặc định nhỏ theo tuyến (connlimit 5 dùng chung); trước đây mặc định SQLAlchemy 5 + 10 = 15 > 5.
    kw: dict = {"connect_args": ca, "pool_size": TUYEN[tuyen_ket_noi()][0], "max_overflow": TUYEN[tuyen_ket_noi()][1]}
    # 87783 (21/12/2026 23:51Z): role vận hành Supabase có connlimit 5; đặt pool nhỏ qua biến môi trường
    # (CFPQ_SBT_POOL_SIZE 1..20, CFPQ_SBT_POOL_MAX_OVERFLOW 0..20). Không đặt thì theo CFPQ_TUYEN (Lô 25).
    import os
    for bien, khoa, lo in (("CFPQ_SBT_POOL_SIZE", "pool_size", 1), ("CFPQ_SBT_POOL_MAX_OVERFLOW", "max_overflow", 0)):
        v = os.environ.get(bien)
        if v is None or v == "":
            continue
        if not v.isdigit() or not lo <= int(v) <= 20:
            raise ModelError(f"{bien} phải là số nguyên {lo}..20")
        kw[khoa] = int(v)
    return create_engine(url, pool_pre_ping=True, **kw)


class SbtStore:
    def __init__(self, engine: Engine | str = "sqlite://", catalog: dict[str, dict] | None = None,
                 clock: Callable[[], float] = time.time, migrate: bool | None = None):
        """migrate (chỉ PostgreSQL): False = không phát DDL, đòi lược đồ có sẵn (tài khoản vận hành quyền tối thiểu);
        None/True = tự tạo bảng còn thiếu như trước (tài khoản owner hoặc SQLite)."""
        self.engine = make_engine(engine) if isinstance(engine, str) else engine
        self.clock = clock
        self.no_ddl = migrate is False and self.engine.dialect.name == "postgresql"
        # ADDENDUM-12 điểm 2: hàm gọi lại khi có người rời Team, chạy trong CÙNG giao dịch với lần đổi Team
        # (AgentAuth đăng ký để thu hồi token và quyền nhiệm vụ của người rời). Chữ ký: (s, sbt_id, scope, removed).
        self.team_hooks: list[Callable] = []
        if self.no_ddl:
            require_schema(self.engine, STORE_TABLES)
        else:
            Base.metadata.create_all(self.engine)
        self._sm = sessionmaker(self.engine, expire_on_commit=False)
        with self._tx() as s:
            if s.get(AuditHead, 1) is None:
                s.add(AuditHead(one=1, hash=GENESIS))
            if catalog:
                have = set(s.scalars(select(IdCatalog.id)))
                for i, v in catalog.items():
                    check_id(i)
                    if i not in have:
                        s.add(IdCatalog(id=i, sources=json.dumps(v["sources"], ensure_ascii=False),
                                        has_page=bool(v["has_page"]), conflict_range=bool(v["conflict_range"])))

    # ---------------- hạ tầng ----------------
    @contextmanager
    def _tx(self) -> Iterator[Session]:
        with self._sm() as s, s.begin():
            yield s

    def _audit(self, s: Session, event_: str, ref: str, actor: str, data: dict) -> None:
        head = s.execute(select(AuditHead).where(AuditHead.one == 1).with_for_update()).scalar_one()
        ts = self.clock()
        body = canonical_json({"ts": ts, "event": event_, "ref": ref, "actor_branch": actor, "data": data})
        h = hashlib.sha256((head.hash + body).encode()).hexdigest()
        s.add(Audit(ts=ts, event=event_, ref=ref, actor_branch=actor, data=canonical_json(data),
                    prev_hash=head.hash, hash=h))
        head.hash = h

    def verify_audit(self) -> dict:
        prev, n = GENESIS, 0
        with self._sm() as s:
            for r in s.scalars(select(Audit).order_by(Audit.seq)):
                body = canonical_json({"ts": r.ts, "event": r.event, "ref": r.ref, "actor_branch": r.actor_branch,
                                       "data": json.loads(r.data)})
                if r.prev_hash != prev or hashlib.sha256((prev + body).encode()).hexdigest() != r.hash:
                    return {"ok": False, "broken_at_seq": r.seq, "checked": n}
                prev, n = r.hash, n + 1
            head = s.get(AuditHead, 1).hash
        return {"ok": head == prev, "entries": n, "head": prev, "head_matches": head == prev}

    @staticmethod
    def _actor(branch: str) -> str:
        if branch not in BRANCHES:
            raise StoreError(f"Nhánh thao tác phải thuộc {sorted(BRANCHES)}")
        return branch

    def catalog_ids(self) -> set[str]:
        with self._sm() as s:
            return set(s.scalars(select(IdCatalog.id)))

    def catalog_entry(self, i: str) -> dict:
        with self._sm() as s:
            r = s.get(IdCatalog, i)
            if r is None:
                raise NotFound(f"ID {i} không có trong danh mục hiện hữu (không được cấp mới)")
            return {"id": r.id, "sources": json.loads(r.sources), "has_page": r.has_page,
                    "conflict_range": r.conflict_range, "is_sbt": s.get(Sbt, i) is not None}

    # ---------------- 1 Siêu Bộ Tam ----------------
    def create_sbt(self, sbt_id: str, leads: dict[str, str], actor_branch: str, chapter: str | None = None) -> dict:
        actor = self._actor(actor_branch)
        if chapter is not None and chapter not in CHAPTERS:
            raise StoreError(f"Chương phải thuộc {sorted(CHAPTERS)}")
        model = SieuBoTam(check_id(sbt_id, "ID Siêu Bộ Tam"), dict(leads))   # luật 3 nhánh, 1 ID = 1 Team chủ nhà
        with self._tx() as s:
            cat = s.get(IdCatalog, sbt_id)
            if cat is None:
                raise StoreError(f"{sbt_id}: ID chưa có trong danh mục hiện hữu (không được cấp mới)")
            if cat.conflict_range:
                raise StoreError(f"{sbt_id}: ID nằm trong vùng xung đột 69110–69119, cần Human Governance xử lý trước")
            errs = check_registry([model])
            if errs:
                raise StoreError("; ".join(errs))
            if s.get(Sbt, sbt_id) is not None:
                raise StoreError(f"{sbt_id}: đã là Siêu Bộ Tam (1 ID = 1 Siêu Bộ Tam)")
            s.add(Sbt(id=sbt_id, host_team=model.host_team, link_mau=model.link_mau, website=model.website,
                      chapter=chapter, created=self.clock()))
            s.flush()
            for b, lead in model.branches.items():
                s.add(SbtBranch(sbt_id=sbt_id, branch=b, lead=lead))
            try:
                s.flush()
            except IntegrityError as e:
                raise StoreError(f"{sbt_id}: vi phạm ràng buộc duy nhất ({e.orig})") from e
            self._audit(s, "SBT_CREATED", sbt_id, actor, {"leads": model.branches, "chapter": chapter,
                                                            "link_mau": model.link_mau})
        return self.get_sbt(sbt_id)

    def _model(self, s: Session, sbt_id: str) -> SieuBoTam:
        row = s.get(Sbt, sbt_id)
        if row is None:
            raise NotFound(f"Không có Siêu Bộ Tam {sbt_id}")
        leads = {b.branch: b.lead for b in s.scalars(select(SbtBranch).where(SbtBranch.sbt_id == sbt_id))}
        return SieuBoTam(row.id, leads, host_team=row.host_team, link_mau=row.link_mau, website=row.website)

    def get_sbt(self, sbt_id: str) -> dict:
        with self._sm() as s:
            m = self._model(s, sbt_id)
            row = s.get(Sbt, sbt_id)
            return {"id": m.id, "host_team": m.host_team, "link_mau": m.link_mau, "website": m.website,
                    "branches": m.branches, "chapter": row.chapter, "chapter_by_first_digit": m.chapter,
                    "group_by_first_digit": m.group, "vi_tri_registry": vi_tri(m.id), "status": row.status,
                    "team": self._members(s, sbt_id, BASE_SCOPE),
                    "missions": [{"mission_key": x.mission_key, "title": x.title, "cloned_from": x.cloned_from}
                                 for x in s.scalars(select(Mission).where(Mission.sbt_id == sbt_id)
                                                    .order_by(Mission.created, Mission.mission_key))]}

    # ---------------- 1 Team Siêu Bộ Tam (Team trong Team) ----------------
    @staticmethod
    def _cur_version(s: Session, sbt_id: str, scope: str) -> int:
        return s.scalar(select(func.coalesce(func.max(TeamMember.version), 0))
                        .where(TeamMember.sbt_id == sbt_id, TeamMember.scope == scope)) or 0

    def _members(self, s: Session, sbt_id: str, scope: str) -> dict[str, list[dict]]:
        v = self._cur_version(s, sbt_id, scope)
        out: dict[str, list[dict]] = {b: [] for b in sorted(BRANCHES)}
        for m in s.scalars(select(TeamMember).where(TeamMember.sbt_id == sbt_id, TeamMember.scope == scope,
                                                     TeamMember.version == v).order_by(TeamMember.pk)):
            out[m.branch].append({"agent": m.agent, "role": m.role})
        return out

    def _write_team(self, s: Session, sbt_id: str, scope: str, support: dict[str, list[Member]]) -> int:
        # Team gốc: đủ 3 nhánh, không trùng, cân bằng ngang quyền. Team nhiệm vụ (hợp nhất 18/12, chỉ thị P6):
        # nhân bản theo nhiệm vụ và năng lực thực tế, KHÔNG giới hạn cứng số lượng → bỏ tỷ lệ cân bằng, vẫn đủ 3 nhánh.
        TeamSieuBoTam(self._model(s, sbt_id), support).validate(balance=(scope == BASE_SCOPE))
        v = self._cur_version(s, sbt_id, scope)
        for old in s.scalars(select(TeamMember).where(TeamMember.sbt_id == sbt_id, TeamMember.scope == scope,
                                                       TeamMember.version == v)):
            old.superseded = True                                      # giữ lịch sử, không xoá
        for b, ms in support.items():
            for m in ms:
                s.add(TeamMember(sbt_id=sbt_id, scope=scope, version=v + 1, branch=b, agent=m.agent, role=m.role))
        return v + 1

    def _removed(self, s: Session, sbt_id: str, scope: str, before: dict[str, list[dict]]) -> set[tuple[str, str]]:
        """(nhánh, tác nhân) có trong Team trước nhưng không còn trong Team hiện tại; người dẫn dắt không tính."""
        leads = self._model(s, sbt_id).branches
        after = self._members(s, sbt_id, scope)
        out = set()
        for b, ms in before.items():
            now_in = {x["agent"] for x in after.get(b, [])}
            out |= {(b, x["agent"]) for x in ms if x["agent"] not in now_in and x["agent"] != leads.get(b)}
        return out

    def _after_team_change(self, s: Session, sbt_id: str, scope: str, before: dict[str, list[dict]]) -> list:
        removed = self._removed(s, sbt_id, scope, before)
        if removed:
            for h in self.team_hooks:
                h(s, sbt_id, scope, removed)
        return sorted([b, a] for b, a in removed)

    def set_team(self, sbt_id: str, support: dict[str, list[Member]], actor_branch: str) -> dict:
        actor = self._actor(actor_branch)
        with self._tx() as s:
            before = self._members(s, sbt_id, BASE_SCOPE) if s.get(Sbt, sbt_id) is not None else {}
            v = self._write_team(s, sbt_id, BASE_SCOPE, support)
            s.flush()
            removed = self._after_team_change(s, sbt_id, BASE_SCOPE, before)
            self._audit(s, "TEAM_SET", sbt_id, actor,
                        {"version": v, "support": {b: [m.agent for m in ms] for b, ms in support.items()},
                         "removed": removed})
        return self.get_sbt(sbt_id)

    def clone_mission(self, sbt_id: str, title: str, actor_branch: str, from_mission: str = BASE_SCOPE) -> dict:
        """Nhân bản Team theo nhiệm vụ: chép Team gốc (hoặc Team nhiệm vụ khác cùng SBT) thành Team con."""
        actor = self._actor(actor_branch)
        if not title or len(title) > 256:
            raise StoreError("Tên nhiệm vụ 1–256 ký tự")
        with self._tx() as s:
            self._model(s, sbt_id)
            if from_mission:
                src = s.get(Mission, from_mission)
                if src is None or src.sbt_id != sbt_id:
                    raise NotFound(f"Nhiệm vụ nguồn không thuộc Siêu Bộ Tam {sbt_id}")
            base = self._members(s, sbt_id, from_mission)
            if not any(base.values()):
                raise StoreError(f"{sbt_id}: Team nguồn chưa có thành viên, chưa nhân bản được")
            key = str(uuid.uuid4())
            s.add(Mission(mission_key=key, sbt_id=sbt_id, title=title, cloned_from=from_mission, created=self.clock()))
            s.flush()
            self._write_team(s, sbt_id, key, {b: [Member(m["agent"], m["role"]) for m in ms]
                                               for b, ms in base.items()})
            self._audit(s, "MISSION_CLONED", sbt_id, actor, {"mission_key": key, "title": title,
                                                               "cloned_from": from_mission})
        return self.get_mission(key)

    def set_mission_team(self, mission_key: str, support: dict[str, list[Member]], actor_branch: str) -> dict:
        actor = self._actor(actor_branch)
        with self._tx() as s:
            mi = s.get(Mission, mission_key)
            if mi is None:
                raise NotFound("Không có nhiệm vụ này")
            before = self._members(s, mi.sbt_id, mission_key)
            v = self._write_team(s, mi.sbt_id, mission_key, support)
            s.flush()
            removed = self._after_team_change(s, mi.sbt_id, mission_key, before)
            self._audit(s, "MISSION_TEAM_SET", mi.sbt_id, actor,
                        {"mission_key": mission_key, "version": v, "removed": removed})
        return self.get_mission(mission_key)

    def get_mission(self, mission_key: str) -> dict:
        with self._sm() as s:
            mi = s.get(Mission, mission_key)
            if mi is None:
                raise NotFound("Không có nhiệm vụ này")
            return {"mission_key": mi.mission_key, "sbt_id": mi.sbt_id, "title": mi.title,
                    "cloned_from": mi.cloned_from, "team": self._members(s, mi.sbt_id, mission_key)}

    def _in_branch(self, s: Session, sbt_id: str, branch: str, agent: str, scope: str = BASE_SCOPE) -> bool:
        m = self._model(s, sbt_id)
        return m.branches.get(branch) == agent or any(x["agent"] == agent
                                                      for x in self._members(s, sbt_id, scope).get(branch, []))

    def agent_in_branch(self, sbt_id: str, branch: str, agent: str, scope: str = BASE_SCOPE) -> bool:
        with self._sm() as s:
            return self._in_branch(s, sbt_id, branch, agent, scope)

    def branch_lead(self, sbt_id: str, branch: str) -> str | None:
        with self._sm() as s:
            return self._model(s, sbt_id).branches.get(branch)

    # ---------------- quyết định ngang quyền 3/3 ----------------
    def propose(self, sbt_id: str, subject: str, actor_branch: str) -> dict:
        actor = self._actor(actor_branch)
        if not subject or len(subject) > 1000:
            raise StoreError("Nội dung đề xuất 1–1000 ký tự")
        with self._tx() as s:
            self._model(s, sbt_id)
            key = str(uuid.uuid4())
            s.add(Decision(decision_key=key, sbt_id=sbt_id, subject=subject, created=self.clock()))
            self._audit(s, "DECISION_PROPOSED", sbt_id, actor, {"decision_key": key, "subject": subject})
        return self.get_decision(key)

    def vote(self, decision_key: str, branch: str, approve: bool, voter: str) -> dict:
        """Mỗi nhánh chỉ bỏ phiếu của chính mình, một lần. Một phiếu chống = REJECTED; đủ 3 thuận = PASSED (chờ HG)."""
        self._actor(branch)
        with self._tx() as s:
            d = s.get(Decision, decision_key)
            if d is None:
                raise NotFound("Không có đề xuất này")
            if d.outcome != OUTCOME_OPEN:
                raise StoreError(f"Đề xuất đã kết thúc: {d.outcome}")
            m = self._model(s, d.sbt_id)
            if m.branches[branch] != voter:
                raise StoreError(f"Chỉ tác nhân dẫn dắt nhánh {branch} của {d.sbt_id} được bỏ phiếu cho nhánh này")
            if s.get(Vote, (decision_key, branch)) is not None:
                raise StoreError(f"Nhánh {branch} đã bỏ phiếu")
            s.add(Vote(decision_key=decision_key, branch=branch, approve=approve, voter=voter, ts=self.clock()))
            s.flush()
            votes = {v.branch: v.approve for v in s.scalars(select(Vote).where(Vote.decision_key == decision_key))}
            if not approve:
                d.outcome = OUTCOME_REJECTED
            elif m.decide(votes):
                d.outcome = OUTCOME_PASSED
            self._audit(s, "VOTE", d.sbt_id, branch, {"decision_key": decision_key, "approve": approve,
                                                       "outcome": d.outcome})
        return self.get_decision(decision_key)

    def get_decision(self, decision_key: str) -> dict:
        with self._sm() as s:
            d = s.get(Decision, decision_key)
            if d is None:
                raise NotFound("Không có đề xuất này")
            votes = {v.branch: v.approve for v in s.scalars(select(Vote).where(Vote.decision_key == decision_key))}
            return {"decision_key": d.decision_key, "sbt_id": d.sbt_id, "subject": d.subject, "votes": votes,
                    "outcome": d.outcome, "ack": "NOT_SELF_ACK • HUMAN GOVERNANCE QUYẾT ĐỊNH CUỐI"}

    # ---------------- Tổng Team 111 và đội hình nhân rộng ----------------
    def create_formation(self, kind: str, host_team: str, name: str, actor_branch: str, dry_run: bool = True) -> dict:
        actor = self._actor(actor_branch)
        if kind not in FORMATIONS:
            raise StoreError(f"Loại đội hình phải thuộc {sorted(FORMATIONS)}")
        with self._tx() as s:
            if s.get(IdCatalog, host_team) is None:
                raise StoreError(f"Chủ nhà {host_team}: ID chưa có trong danh mục hiện hữu")
            if s.get(Formation, (kind, host_team)) is not None:
                raise StoreError(f"Đội hình {kind} của chủ nhà {host_team} đã có (không tạo trùng)")
            s.add(Formation(kind=kind, host_team=host_team, name=name, capacity=FORMATIONS[kind][0],
                            dry_run=dry_run, created=self.clock()))
            self._audit(s, "FORMATION_CREATED", f"{kind}:{host_team}", actor, {"name": name, "dry_run": dry_run})
        return self.formation(kind, host_team)

    def add_to_formation(self, kind: str, host_team: str, sbt_ids: list[str], actor_branch: str) -> dict:
        actor = self._actor(actor_branch)
        with self._tx() as s:
            f = s.get(Formation, (kind, host_team))
            if f is None:
                raise NotFound(f"Không có đội hình {kind} của {host_team}")
            have = set(s.scalars(select(FormationSlot.sbt_id).where(FormationSlot.kind == kind,
                                                                     FormationSlot.host_team == host_team)))
            n = len(have)
            if len(set(sbt_ids)) != len(sbt_ids) or have & set(sbt_ids):
                raise StoreError("Trùng Siêu Bộ Tam trong đội hình")
            if n + len(sbt_ids) > f.capacity:
                raise StoreError(f"Vượt sức chứa {f.capacity} (đang có {n}, thêm {len(sbt_ids)})")
            exist = set(s.scalars(select(Sbt.id).where(Sbt.id.in_(sbt_ids)))) if sbt_ids else set()
            missing = [i for i in sbt_ids if i not in exist]
            if missing:
                raise StoreError(f"Chưa là Siêu Bộ Tam: {missing[:5]} ({len(missing)})")
            for k, i in enumerate(sbt_ids):
                s.add(FormationSlot(kind=kind, host_team=host_team, slot=n + k + 1, sbt_id=i))
            self._audit(s, "FORMATION_ADDED", f"{kind}:{host_team}", actor, {"count": len(sbt_ids),
                                                                            "first": sbt_ids[:3]})
        return self.formation(kind, host_team)

    def formation(self, kind: str, host_team: str) -> dict:
        with self._sm() as s:
            f = s.get(Formation, (kind, host_team))
            if f is None:
                raise NotFound(f"Không có đội hình {kind} của {host_team}")
            ids = list(s.scalars(select(FormationSlot.sbt_id).where(FormationSlot.kind == kind,
                                                                     FormationSlot.host_team == host_team)
                                 .order_by(FormationSlot.slot)))
            ch = {c: 0 for c in CHAPTERS}
            gr: dict[str, int] = {}
            for i in ids:
                m = SieuBoTam(i, {b: b for b in BRANCHES})
                ch[m.chapter] += 1
                gr[m.group] = gr.get(m.group, 0) + 1
            full = len(ids) == f.capacity
            return {"kind": kind, "host_team": host_team, "name": f.name, "capacity": f.capacity,
                    "count": len(ids), "dry_run": f.dry_run,
                    "status": "DU_SUC_CHUA_CHO_HUMAN_GOVERNANCE" if full else "DANG_LAP",
                    "coverage_by_first_digit": {"by_chapter": ch, "by_group": dict(sorted(gr.items()))},
                    "coverage_theo_registry": phu_theo_registry(ids),
                    "grid": FORMATIONS[kind][1]}

    def formations_hosted(self, host_team: str) -> list[dict]:
        """Chỉ đọc: các đội hình mà Siêu Bộ Tam này làm chủ nhà (cho báo cáo tự động)."""
        with self._sm() as s:
            kinds = list(s.scalars(select(Formation.kind).where(Formation.host_team == host_team)
                                   .order_by(Formation.kind)))
        return [self.formation(k, host_team) for k in kinds]

    @staticmethod
    def grid_cell(kind: str, slot: int) -> tuple[int, ...]:
        dims = FORMATIONS[kind][1]
        if dims is None:
            return (slot,)
        i, out = slot - 1, []
        for d in reversed(dims):
            out.append(i % d)
            i //= d
        return tuple(x + 1 if k == len(dims) - 1 else x for k, x in enumerate(reversed(out)))

    # ---------------- bất biến toàn hệ ----------------
    def check_all(self) -> dict:
        with self._sm() as s:
            ids = list(s.scalars(select(Sbt.id)))
            models = [self._model(s, i) for i in ids]
        cat = self.catalog_ids()
        errs = check_registry(models, cat)
        for m in models:
            if m.host_team != m.id or m.link_mau != LINK_BASE + m.id:
                errs.append(f"{m.id}: vi phạm 1 ID = 1 Team chủ nhà = 1 Link Mẫu")
        return {"ok": not errs, "sbt_count": len(models), "errors": errs[:50]}

    def bulk_create(self, ids: list[str], leads: dict[str, str], actor_branch: str) -> int:
        """Tạo nhiều Siêu Bộ Tam trong một giao dịch (dùng cho nhân rộng / đo quy mô). Mọi ID phải có trong danh mục."""
        actor = self._actor(actor_branch)
        models = [SieuBoTam(check_id(i), dict(leads)) for i in ids]
        errs = check_registry(models, self.catalog_ids())
        if errs:
            raise StoreError("; ".join(errs[:5]))
        with self._tx() as s:
            now = self.clock()
            s.add_all([Sbt(id=m.id, host_team=m.host_team, link_mau=m.link_mau, website=m.website, created=now)
                       for m in models])
            s.flush()
            s.add_all([SbtBranch(sbt_id=m.id, branch=b, lead=l) for m in models for b, l in m.branches.items()])
            self._audit(s, "SBT_BULK_CREATED", f"{len(ids)}", actor, {"count": len(ids), "first": ids[:3]})
        return len(models)
