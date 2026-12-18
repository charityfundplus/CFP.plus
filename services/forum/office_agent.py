"""Văn Phòng 3374 • đường riêng cho SI AI bằng token Gateway 3.0 (cfpa_…), theo nhiệm vụ, có hạn, thu hồi được.

Thiết kế: forum-3374/xac-thuc-si-ai/THIET-KE.md (bản 2, sửa theo 87783 lúc 07:10Z 18/12/2026).
- Một hệ xác thực: dùng AgentAuth của Gateway 3.0 (đọc bằng role chỉ SELECT), Diễn đàn không có bảng token riêng.
- Token SI AI chỉ được scope read (+ offline_access). Token có propose/write bị từ chối ở đây (87783 X7).
- Quyền làm việc = quyền executor/reviewer do cổng HG cấp trên đúng 1 nhiệm vụ (mission_key).
- Gắn nhiệm vụ và người thực thi/kiểm chứng của một việc: chỉ người (phiên cookie, người duy trì Văn Phòng hoặc Governance),
  khoá ngay khi người thực thi nhận việc (87783 mục "chưa khớp mã").
- Mỗi lần gọi đều kiểm lại: token còn hạn và chưa thu hồi, hạn token không vượt hạn thử, tác nhân chỉ có 1 token sống,
  tác nhân còn trong Team (rời Team là mất quyền ở lần gọi kế), quyền nhiệm vụ còn hạn và chưa thu hồi.
- Bearer cfpa_ chỉ dùng được trên danh sách trắng; mọi đường /api khác trả 403 (close, tạo việc, thêm người duy trì…).
- Nhật ký ghi `agent:<ID Số>:<credential_id>`, không bao giờ ghi token.

Bản này là mã thử trên PostgreSQL cục bộ (tests/forum/test_office_agent.py). Chưa nối vào app.py, chưa có migration
Supabase: việc đó của Backend sau khi 87783 đạt và Human Governance quyết mở cổng HG. SANDBOX PRACTICE GO • PRODUCTION NO GO.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Callable

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import (Boolean, Column, DateTime, ForeignKey, Integer, MetaData, String, Table, func, insert, select,
                        text as sql_text, update)
from sqlalchemy.engine import Engine

from services.forum.office import (TRANSITIONS, EvidenceIn, ReviewIn, TransitionIn, audit_t, evidence_t,
                                   maintainers_t, pairs_t, reviews_t, roles_t, task_events_t, tasks_t)

TRIAL_END = datetime(2026, 12, 25, 4, 42, tzinfo=timezone.utc).timestamp()   # HG 18/12 04:42Z: phạm vi thử 7 ngày
ALLOWED_SCOPES = {"read", "offline_access", "execute_approved"}               # SI AI: chỉ đọc + quyền HG theo nhiệm vụ
ID_SO = r"^[0-9A-Za-z@._-]{1,64}$"

bind_md = MetaData()
bindings_t = Table("office_agent_bindings", bind_md,
                   Column("task_id", Integer, ForeignKey(tasks_t.c.id), primary_key=True),
                   Column("mission_key", String(36), nullable=False),
                   Column("assignee_agent", String(64), nullable=False),
                   Column("reviewer_agent", String(64), nullable=False),
                   Column("bound_by", Integer, nullable=False),
                   Column("locked", Boolean, nullable=False, default=False),
                   Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()))

# Danh sách trắng cho Bearer cfpa_ (phương thức, đường). Mọi đường /api khác với Bearer cfpa_ → 403.
WHITELIST = [("GET", re.compile(r"^/api/office/agent/tasks/\d+$")),
             ("POST", re.compile(r"^/api/office/agent/tasks/\d+/(ack|start|submit|evidence|review)$"))]


class BindingIn(BaseModel):
    mission_key: str = Field(min_length=36, max_length=36)
    assignee_agent: str = Field(pattern=ID_SO)
    reviewer_agent: str = Field(pattern=ID_SO)


class AgentGate:
    """Kiểm token SI AI bằng AgentAuth của Gateway 3.0 (cùng bảng agent_credential / agent_hg_grant, role chỉ đọc)."""

    def __init__(self, auth, clock: Callable[[], float] | None = None, trial_end: float = TRIAL_END):
        self.auth = auth                      # cfpq.agent_auth.AgentAuth trên engine role chỉ SELECT
        self.store = auth.store
        self.clock = clock or (lambda: self.store.clock())
        self.trial_end = trial_end

    def check(self, token: str):
        from cfpq.agent_auth import AgentCredential, AuthError
        try:
            p = self.auth.principal(token)
        except AuthError as e:
            raise HTTPException(401, str(e)) from e
        extra = set(p.scopes) - ALLOWED_SCOPES
        if extra:
            raise HTTPException(403, f"Token SI AI chỉ được read/offline_access; token này có {sorted(extra)} (87783 X7)")
        with self.store._sm() as s:
            c = s.get(AgentCredential, p.credential_id)
            live = s.scalar(select(func.count()).select_from(AgentCredential).where(
                AgentCredential.agent == p.agent, AgentCredential.revoked.is_(False),
                AgentCredential.expires > self.clock()))
        if c.expires > self.trial_end:
            raise HTTPException(403, "Hạn token vượt phạm vi thử Human Governance đã duyệt (25/12/2026 11:42 UTC+7)")
        if live > 1:
            raise HTTPException(403, "Tác nhân có hơn 1 token còn sống: thu hồi token cũ trước khi dùng token mới")
        if not self.store.agent_in_branch(p.sbt_id, p.branch, p.agent):
            raise HTTPException(403, f"{p.agent} không còn trong Team nhánh {p.branch} của {p.sbt_id}")
        return p


def bearer_token(h: str) -> str:
    """Tách token Bearer đúng một cách cho cả chặn danh sách trắng và đường tác nhân (87783: hai dấu cách lọt
    danh sách trắng nếu hai nơi tách khác nhau). Trả "" nếu không phải Bearer."""
    parts = (h or "").split(None, 1)
    return parts[1].strip() if len(parts) == 2 and parts[0].lower() == "bearer" else ""


DENY_HEADERS = {"Cache-Control": "no-store",
                "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'"}


def install(app: FastAPI, engine: Engine, gate: AgentGate, current_user) -> None:
    """Gắn đường SI AI + chặn Bearer ngoài danh sách trắng. engine = CSDL Văn Phòng (cfp_office)."""
    bind_md.create_all(engine)

    @app.middleware("http")
    async def bearer_whitelist(request: Request, call_next):
        tok = bearer_token(request.headers.get("authorization", ""))
        if tok.startswith("cfpa_") and request.url.path.startswith("/api/"):
            if not any(request.method == m and rx.match(request.url.path) for m, rx in WHITELIST):
                return JSONResponse({"detail": "Token SI AI không dùng được ở đường này (chỉ danh sách trắng)"},
                                    status_code=403, headers=DENY_HEADERS)
        return await call_next(request)

    app.include_router(build_router(engine, gate, current_user))


def build_router(engine: Engine, gate: AgentGate, current_user) -> APIRouter:
    r = APIRouter(prefix="/api/office/agent", tags=["office-agent"])

    def agent(request: Request):
        tok = bearer_token(request.headers.get("authorization", ""))
        if not tok.startswith("cfpa_"):
            raise HTTPException(401, "Cần token riêng của tác nhân (Bearer cfpa_…)")
        return gate.check(tok)

    def human(request: Request) -> dict:
        if request.headers.get("authorization", "").strip().lower().startswith("bearer"):
            raise HTTPException(403, "Gắn nhiệm vụ chỉ do người giao việc (phiên đăng nhập), không do token")
        u = current_user(request)
        if not u:
            raise HTTPException(401, "Vui lòng đăng nhập.")
        return u

    def who(p) -> str:
        return f"agent:{p.agent}:{p.credential_id}"

    def audit(c, actor_id, action: str, tid: int, data: dict) -> None:
        c.execute(insert(audit_t).values(actor_id=actor_id, action=action, ref=f"task:{tid}",
                                         data=json.dumps(data, ensure_ascii=False, default=str)))

    def load(c, tid: int) -> tuple[dict, dict]:
        t = c.execute(select(tasks_t).where(tasks_t.c.id == tid).with_for_update()).mappings().first()
        b = c.execute(select(bindings_t).where(bindings_t.c.task_id == tid).with_for_update()).mappings().first()
        if not t or not b:
            raise HTTPException(404, "Không có nhiệm vụ gắn cho SI AI.")
        return dict(t), dict(b)

    def as_executor(p, b: dict) -> None:
        if p.agent != b["assignee_agent"] or b["mission_key"] not in p.missions("executor"):
            raise HTTPException(403, f"{p.agent} không có quyền thực hiện nhiệm vụ của việc này")

    def received_by_agent(b: dict) -> None:
        # Chỉ làm tiếp việc mà chính SI AI đã nhận (ack bằng token). Việc người đã nhận bằng đăng nhập thì không.
        if not b["locked"]:
            raise HTTPException(409, "Việc chưa được SI AI nhận bằng token: không thao tác tiếp được.")

    def move(c, t: dict, actor_id: int, to: str, p, note: str) -> None:
        n = c.execute(update(tasks_t).where(tasks_t.c.id == t["id"], tasks_t.c.status == t["status"])
                      .values(status=to, updated_at=func.now())).rowcount
        if n != 1:
            raise HTTPException(409, "Trạng thái nhiệm vụ vừa thay đổi, hãy tải lại.")
        c.execute(insert(task_events_t).values(task_id=t["id"], actor_id=actor_id, from_status=t["status"],
                                               to_status=to, note=f"[{who(p)}] {note}"[:2000]))
        audit(c, None, f"task.{to.lower()}", t["id"], {"from": t["status"], "to": to, "actor": who(p)})

    @r.put("/tasks/{tid}/binding")
    def bind(tid: int, data: BindingIn, user=Depends(human)):
        if data.assignee_agent == data.reviewer_agent:
            raise HTTPException(422, "Người kiểm chứng phải khác người thực thi.")
        with engine.begin() as c:
            t = c.execute(select(tasks_t).where(tasks_t.c.id == tid).with_for_update()).mappings().first()
            if not t:
                raise HTTPException(404, "Không có nhiệm vụ.")
            cid = c.execute(select(pairs_t.c.canonical_id).where(pairs_t.c.id == t["pair_id"])).scalar()
            staff = c.execute(select(roles_t.c.role).where(roles_t.c.user_id == user["id"],
                                                           roles_t.c.role == "governance")).first()
            maint = c.execute(select(maintainers_t.c.user_id).where(maintainers_t.c.canonical_id == cid,
                                                                    maintainers_t.c.user_id == user["id"])).first()
            if not (staff or maint or user["id"] == t["created_by"]):
                raise HTTPException(403, "Chỉ người giao việc, người duy trì Văn Phòng hoặc Governance gắn nhiệm vụ.")
            if t["status"] != "QUEUED":   # đã có người nhận (bằng token hay bằng đăng nhập) hoặc đã xong: khoá
                raise HTTPException(409, f"Việc đang {t['status']}: chỉ gắn hay đổi người thực thi khi việc còn mở.")
            old = c.execute(select(bindings_t).where(bindings_t.c.task_id == tid).with_for_update()).mappings().first()
            if old and old["locked"]:
                raise HTTPException(409, "Việc đã được nhận: không đổi nhiệm vụ hay người thực thi nữa.")
            vals = dict(mission_key=data.mission_key, assignee_agent=data.assignee_agent,
                        reviewer_agent=data.reviewer_agent, bound_by=user["id"])
            if old:
                c.execute(update(bindings_t).where(bindings_t.c.task_id == tid).values(**vals, updated_at=func.now()))
            else:
                c.execute(insert(bindings_t).values(task_id=tid, locked=False, **vals))
            audit(c, user["id"], "agent.bind", tid, vals)
        return {"task_id": tid, **vals, "locked": False}

    @r.get("/tasks/{tid}")
    def view(tid: int, p=Depends(agent)):
        with engine.connect() as c:
            t = c.execute(select(tasks_t).where(tasks_t.c.id == tid)).mappings().first()
            b = c.execute(select(bindings_t).where(bindings_t.c.task_id == tid)).mappings().first()
            if not t or not b or p.agent not in (b["assignee_agent"], b["reviewer_agent"]):
                raise HTTPException(404, "Không có nhiệm vụ.")
            ev = c.execute(select(evidence_t.c.kind, evidence_t.c.url, evidence_t.c.sha).where(
                evidence_t.c.task_id == tid)).mappings().all()
        return {"id": tid, "title": t["title"], "acceptance": t["acceptance"], "status": t["status"],
                "mission_key": b["mission_key"], "assignee_agent": b["assignee_agent"],
                "reviewer_agent": b["reviewer_agent"], "locked": b["locked"], "evidence": [dict(x) for x in ev]}

    def step(tid: int, action: str, data: TransitionIn, p):
        src, dst, _ = TRANSITIONS[action]
        with engine.begin() as c:
            t, b = load(c, tid)
            as_executor(p, b)
            if action != "ack":
                received_by_agent(b)
            if t["status"] not in src:
                raise HTTPException(409, f"Không thể '{action}' khi nhiệm vụ đang {t['status']}.")
            if action == "submit" and not c.execute(select(func.count()).select_from(evidence_t).where(
                    evidence_t.c.task_id == tid)).scalar_one():
                raise HTTPException(422, "Cần ít nhất một Evidence trước khi chuyển Review.")
            if action == "ack":
                c.execute(update(bindings_t).where(bindings_t.c.task_id == tid).values(locked=True))
            move(c, t, t["assignee_id"], dst, p, data.note)
        return {"id": tid, "status": dst}

    @r.post("/tasks/{tid}/ack")
    def ack(tid: int, data: TransitionIn, p=Depends(agent)):
        return step(tid, "ack", data, p)

    @r.post("/tasks/{tid}/start")
    def start(tid: int, data: TransitionIn, p=Depends(agent)):
        return step(tid, "start", data, p)

    @r.post("/tasks/{tid}/submit")
    def submit(tid: int, data: TransitionIn, p=Depends(agent)):
        return step(tid, "submit", data, p)

    @r.post("/tasks/{tid}/evidence", status_code=201)
    def evidence(tid: int, data: EvidenceIn, p=Depends(agent)):
        with engine.begin() as c:
            t, b = load(c, tid)
            as_executor(p, b)
            received_by_agent(b)
            if t["status"] not in {"ACKED", "IN_PROGRESS"}:
                raise HTTPException(409, f"Không nộp Evidence khi nhiệm vụ đang {t['status']}.")
            eid = c.execute(insert(evidence_t).values(task_id=tid, kind=data.kind, url=data.url, sha=data.sha,
                                                      description=f"[{who(p)}] {data.description}"[:4000],
                                                      submitted_by=t["assignee_id"]).returning(evidence_t.c.id)).scalar_one()
            audit(c, None, "evidence.create", tid, {"actor": who(p), "kind": data.kind, "url": data.url})
        return {"id": eid}

    @r.post("/tasks/{tid}/review", status_code=201)
    def review(tid: int, data: ReviewIn, p=Depends(agent)):
        with engine.begin() as c:
            t, b = load(c, tid)
            if p.agent != b["reviewer_agent"] or p.agent == b["assignee_agent"] \
                    or b["mission_key"] not in p.missions("reviewer"):
                raise HTTPException(403, f"{p.agent} không có quyền kiểm chứng nhiệm vụ của việc này")
            if t["status"] != "IN_REVIEW":
                raise HTTPException(409, f"Nhiệm vụ đang {t['status']}, chưa sẵn sàng nghiệm thu.")
            c.execute(insert(reviews_t).values(task_id=tid, reviewer_id=t["reviewer_id"], decision=data.decision,
                                               notes=f"[{who(p)}] {data.notes}"[:4000]))
            to = "ACCEPTED" if data.decision == "ACCEPT" else "CHANGES_REQUESTED"
            move(c, t, t["reviewer_id"], to, p, data.notes)
        return {"id": tid, "status": to}

    return r


# Bảng của Backend SBT mà role đọc của Diễn đàn cần (T15): đủ cho AgentAuth.principal + agent_in_branch, không hơn.
READER_TABLES = ("agent_credential", "agent_hg_grant", "sbt_audit_head", "sbt", "sbt_branch", "sbt_member")


def reader_grant_sql(role: str, schema: str = "public") -> list[str]:
    return [f"GRANT USAGE ON SCHEMA {schema} TO {role}"] + [
        f"GRANT SELECT ON {schema}.{t} TO {role}" for t in READER_TABLES]


__all__ = ["AgentGate", "BindingIn", "READER_TABLES", "TRIAL_END", "WHITELIST", "build_router", "install",
           "reader_grant_sql"]
