"""API Siêu Bộ Tam dùng chung cho ba nhánh ngang quyền 6789 • 6788 • 6776.

Mọi thao tác ghi bắt buộc header `X-CFP-Branch` (nhánh thao tác, ghi vào nhật ký kiểm toán). Không nhánh nào có
endpoint riêng hay quyền hơn nhánh khác. Không có endpoint tạo ID, xoá dữ liệu hay ACK.
Cầu nối Gateway 3.0: chỉ Siêu Bộ Tam đã có trong backend mới đăng ký tác nhân / giao việc được, và tác nhân phải
là người dẫn dắt hoặc thành viên của đúng nhánh đó (chống phân công giả).
"""

from __future__ import annotations

import os

from typing import Any, Callable

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from ..core import ModelError
from .model import Member
from .board import build_handoff, build_report, render_board
from .page import render_sbt_page
from .store import NotFound, SbtStore

_ID = r"^[0-9]{1,256}$"
_BR = "^(6789|6788|6776)$"


class SbtIn(BaseModel):
    id: str = Field(pattern=_ID)
    leads: dict[str, str]
    chapter: str | None = Field(default=None, pattern="^[0-9]$")


class MemberIn(BaseModel):
    agent: str = Field(min_length=1, max_length=128)
    role: str = Field(min_length=1, max_length=256)


class TeamIn(BaseModel):
    support: dict[str, list[MemberIn]]


class MissionIn(BaseModel):
    title: str = Field(min_length=1, max_length=256)
    from_mission: str = Field(default="", max_length=36)


class ProposalIn(BaseModel):
    subject: str = Field(min_length=1, max_length=1000)


class VoteIn(BaseModel):
    voter: str = Field(min_length=1, max_length=128)
    approve: bool


class FormationIn(BaseModel):
    kind: str
    host_team: str = Field(pattern=_ID)
    name: str = Field(min_length=1, max_length=256)
    dry_run: bool = True


class FormationAddIn(BaseModel):
    sbt_ids: list[str] = Field(min_length=1, max_length=25000)


class SbtWorkerIn(BaseModel):
    worker_id: str = Field(min_length=1, max_length=128)
    branch: str = Field(pattern=_BR)
    capabilities: list[str] = Field(max_length=64)
    max_leases: int = Field(default=1, ge=1, le=16)


class SbtTaskIn(BaseModel):
    kind: str
    seed: int = Field(ge=0, le=2**32 - 1)
    params: dict[str, Any] = Field(default_factory=dict)
    branch: str | None = Field(default=None, pattern=_BR)
    mission_key: str = Field(default="", max_length=36)
    idem_key: str | None = Field(default=None, max_length=128)


def _support(body: TeamIn) -> dict[str, list[Member]]:
    return {b: [Member(m.agent, m.role) for m in ms] for b, ms in body.support.items()}


OPERATOR = "OPERATOR"


def make_actor(auth: Callable, authz=None, legacy_shared_token: bool = False) -> Callable:
    """Trả hàm tạo dependency `actor(scope, operator_ok)` → (nhánh thao tác, Principal | None).

    Chế độ cũ (authz=None, như P2): một token chung + header X-CFP-Branch tự khai.
    Chế độ P3 (authz bật): token riêng từng tác nhân; nhánh lấy từ token. Token operator (CFPQ_API_TOKEN) chỉ
    được đọc, tạo Siêu Bộ Tam, đặt Team gốc và quản lý token — không bỏ phiếu, không giao/thực thi việc."""
    from ..agent_auth import AuthError, require

    def actor(scope: str, operator_ok: bool = False, need_branch: bool = True):
        def dep(authorization: str = Header(default=""), x_cfp_branch: str = Header(default="")):
            tok = authorization.removeprefix("Bearer ").strip()
            if authz is None or not tok.startswith("cfpa_"):
                auth(authorization)                              # 503 fail-closed / 401 như P2
                if authz is not None and not (operator_ok or scope == "read"):
                    raise HTTPException(403, "Thao tác này cần token riêng của tác nhân (P3)")
                if authz is None and not legacy_shared_token and scope != "read":
                    raise HTTPException(503, "Ghi vào Backend Siêu Bộ Tam cần xác thực riêng từng tác nhân — "
                                             "token chung bị từ chối (fail-closed)")
                if (scope == "read" or not need_branch) and not x_cfp_branch:
                    return None, None
                if x_cfp_branch not in ("6789", "6788", "6776"):
                    raise HTTPException(422, "Thiếu hoặc sai header X-CFP-Branch (6789 | 6788 | 6776)")
                return x_cfp_branch, None
            try:
                p = require(authz.principal(tok), scope)
            except AuthError as e:
                raise HTTPException(401 if "hợp lệ" in str(e) or "Cần token" in str(e) else 403, str(e)) from e
            return p.branch, p
        return dep
    return actor


class OfficeEntryIn(BaseModel):
    title: str = Field(min_length=1, max_length=256)
    body: str = Field(default="", max_length=8000)
    ref: str = Field(default="", max_length=512)
    mission_key: str = Field(default="", max_length=36)
    supersedes: int | None = Field(default=None, ge=1)


class OfficeReviewIn(BaseModel):
    verdict: str = Field(pattern="^(PASS|FAIL)$")
    note: str = Field(default="", max_length=4000)


def build_router(store: SbtStore, auth: Callable, gw=None, kinds: dict | None = None, authz=None,
                 legacy_shared_token: bool = False, upgrade=None) -> APIRouter:
    r = APIRouter(prefix="/sbt", tags=["Siêu Bộ Tam"])
    actor = make_actor(auth, authz, legacy_shared_token)

    def own(p, sbt_id: str) -> None:                             # tác nhân chỉ thao tác trên Siêu Bộ Tam của mình
        if p is not None and p.sbt_id != sbt_id:
            raise HTTPException(403, f"Token của {p.agent} gắn với Siêu Bộ Tam {p.sbt_id}, không phải {sbt_id}")

    def team_writer(p) -> None:
        """THIET-KE mục 2 điểm 1 + 87783 (G1, G8, G10, M1, M4): sửa Team gốc, tạo hay nhân bản nhiệm vụ và sửa Team
        nhiệm vụ không nhận token tác nhân thường, kể cả người dẫn dắt nhánh (giữ ngang quyền 3/3). Chỉ tác nhân có
        write_noncanonical qua cổng Human Governance, hoặc operator ở route có operator_ok (chỉ Team gốc)."""
        if p is None or "write_noncanonical" in p.scopes:
            return
        raise HTTPException(403, "Sửa Team hoặc tạo nhiệm vụ chỉ do operator (Team gốc) hoặc qua cổng Human "
                                 "Governance (write_noncanonical); token tác nhân, kể cả người dẫn dắt, bị từ chối")

    def call(fn, *a, **k):
        try:
            return fn(*a, **k)
        except NotFound as e:
            raise HTTPException(404, str(e)) from e
        except ModelError as e:
            raise HTTPException(409, str(e)) from e

    @r.get("/catalog/{cfp_id}")
    def catalog(cfp_id: str, a=Depends(actor("read"))) -> dict:
        return call(store.catalog_entry, cfp_id)

    @r.post("", status_code=201)
    def create(body: SbtIn, a=Depends(actor("propose", operator_ok=True))) -> dict:
        if a[1] is not None:
            raise HTTPException(403, "Tạo Siêu Bộ Tam do operator thực hiện theo danh sách Human Governance")
        return call(store.create_sbt, body.id, body.leads, a[0], body.chapter)

    # ---------- Một luồng điều phối: điều kiện kích hoạt theo ID hiện hữu (chỉ đọc, không kích hoạt) ----------
    from .kich_hoat import san_sang_sbt, san_sang_tong_team

    def _kh_args(cfp_id: str) -> dict:
        try:
            entry = {cfp_id: store.catalog_entry(cfp_id)}
        except NotFound:
            entry = {}
        now = gw.clock() if gw is not None else 0.0
        return {"id_catalog": entry, "store": store, "gw": gw, "now": now,
                "hb_ttl_s": float(os.environ.get("CFPQ_DIEU_PHOI_HB_TTL_S", "15")),
                "hg_gate": bool(authz is not None and getattr(authz, "hg_token", None))}

    def _kh(fn, key: str) -> dict:
        # 87783 (Lô 13): đọc kho hoặc Gateway lỗi thì báo lỗi, không được hiện thành "chưa có bản ghi".
        try:
            return fn(key, **_kh_args(key))
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(503, f"Không đọc được nguồn để lập bảng điều kiện ({type(e).__name__}); "
                                     "bảng không được coi là thiếu bản ghi") from e

    @r.get("/kich-hoat/tong-team/{host_team}")
    def kich_hoat_tong_team(host_team: str, a=Depends(actor("read", operator_ok=True))) -> dict:
        return _kh(san_sang_tong_team, host_team)

    @r.get("/kich-hoat/{cfp_id}")
    def kich_hoat(cfp_id: str, a=Depends(actor("read", operator_ok=True))) -> dict:
        return _kh(san_sang_sbt, cfp_id)

    @r.get("/invariants")
    def invariants(a=Depends(actor("read"))) -> dict:
        return store.check_all()

    @r.get("/audit/verify")
    def audit(a=Depends(actor("read"))) -> dict:
        return store.verify_audit()

    @r.get("/{sbt_id}")
    def get(sbt_id: str, a=Depends(actor("read"))) -> dict:
        return call(store.get_sbt, sbt_id)

    @r.get("/{sbt_id}/page", response_class=HTMLResponse)
    def page(sbt_id: str, a=Depends(actor("read", operator_ok=True))) -> HTMLResponse:   # Website/Link Mẫu, chỉ đọc
        return HTMLResponse(render_sbt_page(call(store.get_sbt, sbt_id)))

    @r.put("/{sbt_id}/team")
    def team(sbt_id: str, body: TeamIn, a=Depends(actor("propose", operator_ok=True))) -> dict:
        own(a[1], sbt_id)
        team_writer(a[1])
        return call(store.set_team, sbt_id, _support(body), a[0])

    @r.post("/{sbt_id}/missions", status_code=201)
    def mission(sbt_id: str, body: MissionIn, a=Depends(actor("propose"))) -> dict:
        own(a[1], sbt_id)
        team_writer(a[1])
        return call(store.clone_mission, sbt_id, body.title, a[0], body.from_mission)

    @r.get("/missions/{mission_key}")
    def get_mission(mission_key: str, a=Depends(actor("read"))) -> dict:
        return call(store.get_mission, mission_key)

    @r.put("/missions/{mission_key}/team")
    def mission_team(mission_key: str, body: TeamIn, a=Depends(actor("propose"))) -> dict:
        msbt = call(store.get_mission, mission_key)["sbt_id"]
        own(a[1], msbt)
        team_writer(a[1])
        return call(store.set_mission_team, mission_key, _support(body), a[0])

    @r.post("/{sbt_id}/decisions", status_code=201)
    def propose(sbt_id: str, body: ProposalIn, a=Depends(actor("propose"))) -> dict:
        own(a[1], sbt_id)
        return call(store.propose, sbt_id, body.subject, a[0])

    @r.post("/decisions/{decision_key}/votes")
    def vote(decision_key: str, body: VoteIn, a=Depends(actor("propose"))) -> dict:
        if a[1] is not None:
            own(a[1], call(store.get_decision, decision_key)["sbt_id"])
            if body.voter != a[1].agent:
                raise HTTPException(403, "Chỉ bỏ phiếu bằng chính danh tính trong token")
        return call(store.vote, decision_key, a[0], body.approve, body.voter)

    @r.get("/decisions/{decision_key}")
    def decision(decision_key: str, a=Depends(actor("read"))) -> dict:
        return call(store.get_decision, decision_key)

    @r.post("/formations", status_code=201)
    def formation(body: FormationIn, a=Depends(actor("propose"))) -> dict:
        if a[1] is not None and not body.dry_run and "write_noncanonical" not in a[1].scopes:
            raise HTTPException(403, "Đội hình chính thức (dry_run=false) cần write_noncanonical qua cổng Human Governance")
        return call(store.create_formation, body.kind, body.host_team, body.name, a[0], body.dry_run)

    @r.post("/formations/{kind}/{host_team}/members")
    def formation_add(kind: str, host_team: str, body: FormationAddIn, a=Depends(actor("propose"))) -> dict:
        f = call(store.formation, kind, host_team)
        if a[1] is not None and not f["dry_run"] and "write_noncanonical" not in a[1].scopes:
            raise HTTPException(403, "Đội hình chính thức cần write_noncanonical qua cổng Human Governance")
        return call(store.add_to_formation, kind, host_team, body.sbt_ids, a[0])

    @r.get("/formations/{kind}/{host_team}")
    def formation_get(kind: str, host_team: str, a=Depends(actor("read"))) -> dict:
        return call(store.formation, kind, host_team)

    # ---------- Văn Phòng Làm Việc • 10 Link Con chức năng (chạy trên Backend, Notion/Canva là nguồn phụ) ----------
    from .office import SLOT_NAME, Office, render_office
    office = Office(store, authz, gw, kinds, upgrade)

    def agent_only(a) -> Any:
        if a[1] is None:
            raise HTTPException(403, "Ghi vào Văn Phòng cần token riêng của tác nhân (operator chỉ đọc)")
        return a[1]

    @r.get("/{sbt_id}/office")
    def office_profile(sbt_id: str, a=Depends(actor("read", operator_ok=True))) -> dict:
        return call(office.profile, sbt_id)

    @r.get("/{sbt_id}/office/page", response_class=HTMLResponse)
    def office_page(sbt_id: str, a=Depends(actor("read", operator_ok=True))) -> HTMLResponse:
        prof = call(office.profile, sbt_id)
        return HTMLResponse(render_office(prof, {n: office.entries(sbt_id, n, 10) for n in SLOT_NAME}))

    @r.get("/{sbt_id}/office/{slot}")
    def office_slot(sbt_id: str, slot: int, a=Depends(actor("read", operator_ok=True))) -> dict:
        if slot not in SLOT_NAME:
            raise HTTPException(404, "Link Con phải trong 0–9")
        d = call(store.get_sbt, sbt_id)
        return {"sbt_id": sbt_id, "so": slot, "ten": SLOT_NAME[slot], "entries": office.entries(sbt_id, slot),
                "live": office.slot_live(sbt_id, slot, d)}

    @r.post("/{sbt_id}/office/{slot}", status_code=201)
    def office_add(sbt_id: str, slot: int, body: OfficeEntryIn, a=Depends(actor("propose"))) -> dict:
        p = agent_only(a)
        own(p, sbt_id)
        return call(office.add, sbt_id, slot, body.title, body.body, author=p.agent, author_sbt=p.sbt_id,
                    branch=p.branch, ref=body.ref, mission_key=body.mission_key, supersedes=body.supersedes)

    @r.post("/{sbt_id}/office/entries/{pk}/review", status_code=201)
    def office_review(sbt_id: str, pk: int, body: OfficeReviewIn, a=Depends(actor("propose"))) -> dict:
        p = agent_only(a)                                  # người kiểm có thể thuộc Siêu Bộ Tam khác (kiểm chéo)
        return call(office.review, sbt_id, pk, body.verdict, body.note, reviewer=p.agent, reviewer_sbt=p.sbt_id,
                    branch=p.branch)

    # ---------- cầu nối Gateway 3.0 ----------
    if gw is not None:
        from ..gw3 import GatewayError

        def g(fn, *a, **k):
            try:
                return fn(*a, **k)
            except GatewayError as e:
                raise HTTPException(409, str(e)) from e

        @r.post("/{sbt_id}/gw3/workers")
        def worker(sbt_id: str, body: SbtWorkerIn, a=Depends(actor("execute_approved", need_branch=False))) -> dict:
            own(a[1], sbt_id)
            if a[1] is not None and (body.worker_id != a[1].agent or body.branch != a[1].branch):
                raise HTTPException(403, "worker_id và nhánh phải đúng danh tính trong token")
            if not call(store.agent_in_branch, sbt_id, body.branch, body.worker_id):
                raise HTTPException(403, f"{body.worker_id} không thuộc nhánh {body.branch} của {sbt_id}")
            unknown = set(body.capabilities) - set(kinds or {})
            if unknown:
                raise HTTPException(422, f"Năng lực không tồn tại: {sorted(unknown)}")
            g(gw.register_worker, body.worker_id, sbt_id, body.branch, body.capabilities, body.max_leases)
            return {"ok": True}

        def _report(sbt_id: str) -> tuple[dict, list, dict]:
            d = call(store.get_sbt, sbt_id)
            tasks = gw.list_tasks(sbt_id)
            forms = store.formations_hosted(sbt_id)
            return d, tasks, build_report(d, tasks, gw.status(), forms)

        @r.get("/{sbt_id}/report")
        def report(sbt_id: str, a=Depends(actor("read", operator_ok=True))) -> dict:      # báo cáo tự động, chỉ đọc
            return _report(sbt_id)[2]

        @r.get("/{sbt_id}/handoff")
        def handoff(sbt_id: str, a=Depends(actor("read", operator_ok=True))) -> dict:    # bàn giao, chỉ đọc
            d = call(store.get_sbt, sbt_id)
            detail = [gw.task(t["task_id"]) for t in gw.list_tasks(sbt_id, limit=1000)]
            return build_handoff(d, detail, gw.verify_audit())

        @r.get("/{sbt_id}/board", response_class=HTMLResponse)
        def board(sbt_id: str, a=Depends(actor("read", operator_ok=True))) -> HTMLResponse:   # bảng giao/nhận/kiểm
            d, tasks, rep = _report(sbt_id)
            return HTMLResponse(render_board(d, tasks, rep))

        @r.post("/{sbt_id}/gw3/tasks")
        def task(sbt_id: str, body: SbtTaskIn, a=Depends(actor("propose", need_branch=False))) -> dict:
            own(a[1], sbt_id)
            call(store.get_sbt, sbt_id)
            if body.mission_key:
                mi = call(store.get_mission, body.mission_key)
                if mi["sbt_id"] != sbt_id:
                    raise HTTPException(409, "Nhiệm vụ không thuộc Siêu Bộ Tam này")
            if body.kind not in (kinds or {}):
                raise HTTPException(404, f"Không có module {body.kind!r}")
            payload = {"seed": body.seed, "params": body.params}
            if body.mission_key:
                payload["mission_key"] = body.mission_key
            return g(gw.submit, body.kind, sbt_id, payload, body.idem_key, body.branch)

    return r
