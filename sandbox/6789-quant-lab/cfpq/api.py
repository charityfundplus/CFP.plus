"""API dùng chung cho các Team SBT • FastAPI • fail-closed khi thiếu token.

Định dạng Work Order theo mẫu `sqz/api.py` (nhánh pplx/6789-v0.2.1-review-r1), ghi là tương thích cfp-gateway.
Hợp đồng cfp-gateway 0.5.7 (main @ f530739): xem `gateway_adapter.py`. "Gateway 3.0": NOT VERIFIED (không tìm thấy).
Không có endpoint giao dịch, không gọi API trả phí, không truy cập mạng.
"""

from __future__ import annotations

import hmac
import pathlib
import os
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from . import __version__
from .core import STATUS, ModelError, check_owner_id
from .domains import PROPOSED_CHAPTER, TITLES as DOMAIN_TITLES
from .gateway_adapter import ALL_MODELS as REGISTRY, GATEWAY_CONTRACT, handle_work_order
from .models import TITLES as FINANCE_TITLES

TITLES = {**FINANCE_TITLES, **DOMAIN_TITLES}

MAX_PARAM_KEYS = 64


class RunIn(BaseModel):
    owner_id: str = Field(description="ID Số CFP+ hiện hữu của Team gửi (không cấp mới)")
    seed: int = Field(ge=0, le=2**32 - 1)
    params: dict[str, Any] = Field(default_factory=dict)


class Gw3WorkerIn(BaseModel):
    worker_id: str = Field(min_length=1, max_length=128)
    sbt_id: str = Field(pattern=r"^[0-9]{1,256}$")
    branch: str = Field(pattern="^(6789|6788|6776)$")
    capabilities: list[str] = Field(max_length=64)
    max_leases: int = Field(default=1, ge=1, le=16)


class Gw3TaskIn(BaseModel):
    kind: str
    owner_sbt: str = Field(pattern=r"^[0-9]{1,256}$")
    seed: int = Field(ge=0, le=2**32 - 1)
    params: dict[str, Any] = Field(default_factory=dict)
    idem_key: str | None = Field(default=None, max_length=128)
    branch: str | None = Field(default=None, pattern="^(6789|6788|6776)$")
    mission_key: str = Field(default="", max_length=36)
    # Yêu cầu cho kiểm tra trước khi giao (HG 21/12/2026 00:38Z); bỏ trống thì payload giữ y như cũ.
    can: list[str] = Field(default_factory=list, max_length=16)
    tai_nguyen: dict[str, float] = Field(default_factory=dict, max_length=8)


class Gw3HeartbeatIn(BaseModel):
    tai_nguyen: dict[str, float] = Field(default_factory=dict, max_length=16)


class Gw3AcceptIn(BaseModel):
    worker_id: str
    fence: int = Field(ge=1)
    ly_do: str = Field(default="", max_length=200)


class Gw3RenewIn(BaseModel):
    worker_id: str
    fence: Any = None          # kiểm kiểu trong handler như /result


class Gw3ResultIn(BaseModel):
    worker_id: str
    # bắt buộc: số nguyên >= 1 nhận từ /claim (P0 F1). Kiểu được kiểm trong handler để mọi giá trị sai
    # (thiếu, 0, âm, chữ, số thực) đều 422 và có dòng kiểm toán (87783, 18/12, ghi chú thấp).
    fence: Any = None
    result: dict[str, Any] | None = None
    error: str | None = Field(default=None, max_length=2000)


class Gw3ReviewIn(BaseModel):
    reviewer_worker: str
    verdict: str = Field(pattern="^(PASS|FAIL)$")
    note: str = Field(default="", max_length=2000)


class WorkOrderIn(BaseModel):
    work_order_id: str = Field(max_length=128)
    source: str = "CMP"
    target: str = "6789"
    task: str  # tên module
    requested_by: str
    seed: int = Field(ge=0, le=2**32 - 1)
    payload: dict[str, Any] = Field(default_factory=dict)


def create_app(token: str | None, gw3_path: str = ":memory:", sbt_db: str | None = None,
               repo_root: str | None = None, agent_auth: bool | None = None, hg_token: str | None = None,
               legacy_shared_token: bool = False, upgrade_db: str | None = None,
               gw3_migrate: bool | None = None, han_muc: dict | None = None,
               sbt_migrate: bool | None = None, gw3_mcp: bool | None = None,
               danh_muc: str = "kho_ma", nap_danh_muc: bool = True,
               hg_khoa_cong_khai: str | None = None, hg_moi_truong: str | None = None,
               hg_khoa_phuc_hoi: str | None = None) -> FastAPI:
    """sbt_db: URL SQLAlchemy cho Backend Siêu Bộ Tam (vd sqlite:///sbt.db). Khi bật, Gateway 3.0 chỉ nhận
    tác nhân / việc của Siêu Bộ Tam đã có trong backend.

    Mặc định (17/12/2026, Human Governance): token chung KHÔNG được ghi vào Backend SBT hay Gateway 3.0. Có backend thì
    xác thực riêng từng tác nhân bật mặc định. `legacy_shared_token=True` chỉ để kiểm tương thích P2 trong test cô lập."""
    if agent_auth is None:
        agent_auth = sbt_db is not None
    from .gw3 import Gateway3, GatewayError, KINDS, run_once

    from .sbt import catalog

    app = FastAPI(title="CFP+ 6789 Quant Lab (SANDBOX)", version=__version__,
                  docs_url=None, redoc_url=None, openapi_url=None)   # như Diễn đàn: không lộ sơ đồ API
    if repo_root is None:                                   # gói nằm trong CFP.plus/sandbox/6789-quant-lab
        guess = pathlib.Path(__file__).resolve().parents[3]
        repo_root = str(guess) if (guess / "registry").is_dir() else None
    # chỉ ID hiện hữu + ID Human Governance đã nêu tên; kho bền: chỉ Registry 9397 (Lô 24, catalog.chon_nguon)
    id_catalog = catalog.build_nguon(danh_muc, repo_root)
    app.state.danh_muc_id = {"nguon": danh_muc, "so_id": len(id_catalog), "nap_vao_kho": nap_danh_muc}
    gw = Gateway3(gw3_path, known_ids=lambda i: i in id_catalog and not id_catalog[i]["conflict_range"],
                  migrate=gw3_migrate,   # ADDENDUM 01: tài khoản vận hành quyền tối thiểu → gw3_migrate=False
                  han_muc=han_muc)       # hạn mức SBT/nhánh/Team (None = không giới hạn); báo qua /gw3/status
    app.state.gw3 = gw                                      # cho lớp điều phối/tự giám sát (cfpq.ops), chỉ tham chiếu
    from .gw3.dispatch import Dispatcher
    disp = Dispatcher(gw, hb_ttl_s=float(os.environ.get("CFPQ_DIEU_PHOI_HB_TTL_S", "15")),
                      accept_s=min(float(os.environ.get("CFPQ_DIEU_PHOI_ACCEPT_S", "10")), gw.lease_s),
                      # vòng nền theo giây, chỉ bật khi tác nhân đầu tiên gửi nhịp tim; 0 = chỉ theo sự kiện
                      chu_ky_s=float(os.environ.get("CFPQ_DIEU_PHOI_CHU_KY_S", "1")))
    app.state.gw3_dispatch = disp

    def auth(authorization: str = Header(default="")) -> None:
        if not token:
            raise HTTPException(503, "Chưa cấu hình CFPQ_API_TOKEN — từ chối (fail-closed)")
        supplied = authorization.removeprefix("Bearer ").strip()
        if not supplied or not hmac.compare_digest(supplied, token):
            raise HTTPException(401, "Token không hợp lệ")

    def _run(name: str, owner: str, seed: int, params: dict) -> dict:
        if name not in REGISTRY:
            raise HTTPException(404, f"Không có module {name!r}")
        if len(params) > MAX_PARAM_KEYS:
            raise HTTPException(422, "Quá nhiều tham số")
        try:
            check_owner_id(owner)
            out = REGISTRY[name].run(params, seed)
        except ModelError as e:
            raise HTTPException(422, str(e)) from e
        out["owner_id"] = owner
        return out

    from .kho_ben_vung import THONG_BAO_503, loai_kho, loi_ket_noi_classes

    kho_tt = {"gw3": loai_kho(gw3_path), "sbt": loai_kho(sbt_db)}
    kho_tt["ben_vung"] = kho_tt["gw3"] == "postgresql" and kho_tt["sbt"] == "postgresql"

    async def _mat_ket_noi_kho(request, exc):   # Lô 16: mất kết nối kho → 503, không 500, không ghi nơi khác
        from fastapi.responses import JSONResponse
        return JSONResponse({"detail": THONG_BAO_503, "kho": kho_tt}, status_code=503,
                            headers={"Cache-Control": "no-store", "Retry-After": "15"})

    for _cls in loi_ket_noi_classes():
        app.add_exception_handler(_cls, _mat_ket_noi_kho)

    @app.get("/health")
    def health() -> dict:
        return {"ok": True, "status": STATUS, "version": __version__, "live_trading": False, "kho": kho_tt}

    @app.get("/models", dependencies=[Depends(auth)])
    def models() -> dict:
        return {"models": [{"name": k, "title": TITLES[k], "version": REGISTRY[k].VERSION,
                            "domain": getattr(REGISTRY[k], "DOMAIN", "finance"),
                            "proposed_chapter": PROPOSED_CHAPTER.get(k, "3 Ba Quỹ / 7 Doanh Nghiệp (đề xuất)"),
                            "compute_class": "CLASSICAL"} for k in REGISTRY]}

    @app.post("/gateway/execute", dependencies=[Depends(auth)])
    def gateway_execute(body: dict[str, Any]) -> dict:
        """Nhận nguyên Work Order của cfp-gateway, trả ExecutorResult (status REVIEW_REQUIRED hoặc BLOCKED)."""
        return handle_work_order(body)

    @app.get("/gateway/contract", dependencies=[Depends(auth)])
    def gateway_contract() -> dict:
        return GATEWAY_CONTRACT

    @app.post("/models/{name}/run", dependencies=[Depends(auth)])
    def run(name: str, body: RunIn) -> dict:
        return _run(name, body.owner_id, body.seed, body.params)

    @app.post("/work-order", dependencies=[Depends(auth)])
    def work_order(body: WorkOrderIn) -> dict:
        if body.target != "6789":
            raise HTTPException(422, "target phải là 6789")
        res = _run(body.task, body.requested_by, body.seed, body.payload)
        return {"work_order_id": body.work_order_id, "source": body.source, "target": body.target,
                "ack": "NOT_SELF_ACK • HUMAN GOVERNANCE REVIEW REQUIRED", "result": res}

    # ---------- Gateway 3.0 (sandbox candidate) ----------
    def _g(fn, *a, **k):
        try:
            return fn(*a, **k)
        except GatewayError as e:
            raise HTTPException(409, str(e)) from e

    sbt_store = None
    authz = None
    if sbt_db:
        from .sbt.routes import build_router
        from .sbt.store import SbtStore
        # nap_danh_muc=False: không ghi danh mục vào kho (chờ Human Governance duyệt); kho chỉ có ID đã nạp trước đó
        sbt_store = SbtStore(sbt_db, id_catalog if nap_danh_muc else None, migrate=sbt_migrate)
        if agent_auth:
            from .agent_auth import AgentAuth
            authz = AgentAuth(sbt_store, hg_token)
        usvc = None
        if upgrade_db is not None and authz is not None:
            from .upgrade.service import UpgradeService
            usvc = UpgradeService(upgrade_db, id_catalog, gw, hg_token)   # sổ 87788 dùng chung Registry + Gateway 3.0
        app.include_router(build_router(sbt_store, auth, gw, KINDS, authz, legacy_shared_token, usvc))
        app.state.sbt_store = sbt_store
        app.state.agent_auth = authz
    if authz is not None:
        _mount_agent_auth(app, auth, authz, hg_khoa_cong_khai, hg_moi_truong, hg_khoa_phuc_hoi)

    def _require_sbt(sbt_id: str) -> None:
        if sbt_store is not None:
            try:
                sbt_store.get_sbt(sbt_id)
            except ModelError as e:
                raise HTTPException(409, f"{sbt_id} chưa là Siêu Bộ Tam trong backend: {e}") from e

    def who(scope: str, operator_ok: bool = False):
        """P2: một token chung. P3 (authz bật): token riêng từng tác nhân + scope; operator chỉ đọc / bảo trì."""
        def dep(authorization: str = Header(default="")):
            tok = authorization.removeprefix("Bearer ").strip()
            if authz is None or not tok.startswith("cfpa_"):
                auth(authorization)
                if authz is not None and not operator_ok:
                    raise HTTPException(403, "Thao tác này cần token riêng của tác nhân (P3)")
                if authz is None and not legacy_shared_token and not operator_ok:
                    # 87783 (17/12): không có backend SBT thì token chung không được đăng ký tác nhân / kiểm duyệt
                    raise HTTPException(503, "Gateway 3.0 ghi cần CFPQ_SBT_DB (xác thực riêng từng tác nhân) — "
                                             "từ chối (fail-closed)")
                return None
            from .agent_auth import AuthError, require
            try:
                return require(authz.principal(tok), scope)
            except AuthError as e:
                raise HTTPException(401 if "hợp lệ" in str(e) else 403, str(e)) from e
        return dep

    def _same(p, worker_id: str) -> None:
        if p is not None and worker_id != p.agent:
            raise HTTPException(403, f"Token của {p.agent} không dùng được cho tác nhân {worker_id}")

    def _exec_missions(p):
        """Tác nhân P3 chỉ nhận việc thuộc nhiệm vụ được cấp vai trò executor; operator/P2 giữ nguyên."""
        if p is None:
            return None
        m = p.missions("executor")
        if not m:
            raise HTTPException(403, "Chưa có quyền thực hiện (executor) cho nhiệm vụ nào — chờ Human Governance")
        return m

    def _role_on_task(p, role: str, task_id: str) -> None:
        if p is None:
            return
        t = _g(gw.task, task_id)
        mk = (t.get("payload") or {}).get("mission_key", "")
        if not mk or mk not in p.missions(role):
            raise HTTPException(403, f"{p.agent} không có vai trò {role} trên nhiệm vụ của việc này")

    @app.post("/gw3/workers")
    def gw3_worker(body: Gw3WorkerIn, p=Depends(who("execute_approved"))) -> dict:
        _require_sbt(body.sbt_id)
        _same(p, body.worker_id)
        if p is not None and (body.sbt_id != p.sbt_id or body.branch != p.branch):
            raise HTTPException(403, "Siêu Bộ Tam và nhánh phải đúng danh tính trong token")
        if sbt_store is not None and not sbt_store.agent_in_branch(body.sbt_id, body.branch, body.worker_id):
            raise HTTPException(403, f"{body.worker_id} không thuộc nhánh {body.branch} của {body.sbt_id}")
        unknown = set(body.capabilities) - set(KINDS)
        if unknown:
            raise HTTPException(422, f"Năng lực không tồn tại: {sorted(unknown)}")
        _g(gw.register_worker, body.worker_id, body.sbt_id, body.branch, body.capabilities, body.max_leases)
        return {"ok": True}

    @app.post("/gw3/tasks")
    def gw3_submit(body: Gw3TaskIn, p=Depends(who("propose"))) -> dict:
        _require_sbt(body.owner_sbt)
        if p is not None and body.owner_sbt != p.sbt_id:
            raise HTTPException(403, "Chỉ giao việc cho Siêu Bộ Tam của chính token")
        if body.kind not in KINDS:
            raise HTTPException(404, f"Không có module {body.kind!r}")
        payload = {"seed": body.seed, "params": body.params}
        if body.mission_key:
            if sbt_store is None:
                raise HTTPException(409, "mission_key cần backend Siêu Bộ Tam")
            try:
                mi = sbt_store.get_mission(body.mission_key)
            except ModelError as e:
                raise HTTPException(404, str(e)) from e
            if mi["sbt_id"] != body.owner_sbt:
                raise HTTPException(409, "Nhiệm vụ không thuộc Siêu Bộ Tam này")
            payload["mission_key"] = body.mission_key
        if body.can:
            payload["can"] = sorted(set(body.can))
        if body.tai_nguyen:
            payload["tai_nguyen"] = body.tai_nguyen
        r = _g(gw.submit, body.kind, body.owner_sbt, payload, body.idem_key, body.branch)
        disp.tick()                                   # điều phối ngay khi nhận việc, không chờ chu kỳ
        return r

    # ---------- giao việc chủ động theo giây (HG 21/12/2026 00:38Z) ----------
    @app.post("/gw3/workers/{worker_id}/heartbeat")
    def gw3_heartbeat(worker_id: str, body: Gw3HeartbeatIn, p=Depends(who("execute_approved"))) -> dict:
        """Nhịp tim của tác nhân (mỗi vài giây): báo tài nguyên, nhận hộp việc (việc được giao + phản hồi kiểm chứng).
        Quyền nhiệm vụ lấy từ token của chính tác nhân; không cấp quyền mới."""
        _same(p, worker_id)
        return _g(disp.heartbeat, worker_id, body.tai_nguyen, None if p is None else _exec_missions(p))

    @app.post("/gw3/tasks/{task_id}/accept")
    def gw3_accept(task_id: str, body: Gw3AcceptIn, p=Depends(who("execute_approved"))) -> dict:
        _same(p, body.worker_id)
        _role_on_task(p, "executor", task_id)
        return _g(disp.accept, task_id, body.worker_id, body.fence)

    @app.post("/gw3/tasks/{task_id}/decline")
    def gw3_decline(task_id: str, body: Gw3AcceptIn, p=Depends(who("execute_approved"))) -> dict:
        _same(p, body.worker_id)
        _role_on_task(p, "executor", task_id)
        return _g(disp.decline, task_id, body.worker_id, body.fence, body.ly_do)

    @app.get("/gw3/dieu-phoi")
    def gw3_dispatch_status(p=Depends(who("read", operator_ok=True))) -> dict:
        return disp.report()

    @app.post("/gw3/dieu-phoi/tick")
    def gw3_dispatch_tick(p=Depends(who("execute_approved", operator_ok=True))) -> dict:
        return _g(disp.tick)

    @app.post("/gw3/workers/{worker_id}/run-once")
    def gw3_run_once(worker_id: str, p=Depends(who("execute_approved"))) -> dict:
        _same(p, worker_id)
        return _g(run_once, gw, worker_id, _exec_missions(p)) or {"idle": True}

    @app.post("/gw3/workers/{worker_id}/claim")
    def gw3_claim(worker_id: str, p=Depends(who("execute_approved"))) -> dict:
        _same(p, worker_id)
        m = _exec_missions(p)
        return (_g(gw.claim, worker_id) if m is None else _g(gw.claim, worker_id, m)) or {"idle": True}

    @app.post("/gw3/tasks/{task_id}/result")
    def gw3_result(task_id: str, body: Gw3ResultIn, p=Depends(who("execute_approved"))) -> dict:
        # Mọi lần nộp bị từ chối với việc có thật đều để lại dấu trong chuỗi kiểm toán (87783, 18/12).
        f = body.fence
        valid = isinstance(f, int) and not isinstance(f, bool) and f >= 1
        logged = f if valid else None                  # không ghi giá trị lạ vào nhật ký (có thể là bất cứ chuỗi nào)
        try:
            _same(p, body.worker_id)
        except HTTPException:
            gw.record_rejected_result(task_id, p.agent, "TOKEN_NOT_FOR_WORKER", logged)
            raise
        try:
            _role_on_task(p, "executor", task_id)
        except HTTPException:
            gw.record_rejected_result(task_id, body.worker_id, "NOT_TASK_EXECUTOR", logged)
            raise
        if f is None:
            gw.record_rejected_result(task_id, body.worker_id, "MISSING_FENCE")
            raise HTTPException(422, "Thiếu fence: gửi số fence nhận từ /claim")
        if not valid:
            gw.record_rejected_result(task_id, body.worker_id, "INVALID_FENCE")
            raise HTTPException(422, "fence phải là số nguyên >= 1 nhận từ /claim")
        if body.error is not None:
            return {"status": _g(gw.fail, task_id, body.worker_id, body.error, fence=body.fence)}
        _g(gw.complete, task_id, body.worker_id, body.result or {}, fence=body.fence)
        return {"status": "REVIEW_REQUIRED"}

    @app.post("/gw3/tasks/{task_id}/renew")
    def gw3_renew(task_id: str, body: Gw3RenewIn, p=Depends(who("execute_approved"))) -> dict:
        """Gia hạn lease (heartbeat). Cùng cổng kiểm như /result: token đúng tác nhân, đúng vai executor của việc,
        fence hợp lệ; mọi lần bị từ chối với việc có thật đều có dòng kiểm toán."""
        f = body.fence
        valid = isinstance(f, int) and not isinstance(f, bool) and f >= 1
        logged = f if valid else None
        try:
            _same(p, body.worker_id)
        except HTTPException:
            gw.record_rejected_result(task_id, p.agent, "RENEW_TOKEN_NOT_FOR_WORKER", logged)
            raise
        try:
            _role_on_task(p, "executor", task_id)
        except HTTPException:
            gw.record_rejected_result(task_id, body.worker_id, "RENEW_NOT_TASK_EXECUTOR", logged)
            raise
        if not valid:
            gw.record_rejected_result(task_id, body.worker_id, "RENEW_INVALID_FENCE")
            raise HTTPException(422, "fence phải là số nguyên >= 1 nhận từ /claim")
        return _g(gw.renew, task_id, body.worker_id, fence=f)

    @app.post("/gw3/tasks/{task_id}/review")
    def gw3_review(task_id: str, body: Gw3ReviewIn, p=Depends(who("execute_approved"))) -> dict:
        _same(p, body.reviewer_worker)                 # bên kiểm duyệt không khai tên tác nhân khác được nữa
        _role_on_task(p, "reviewer", task_id)          # HG 22:30Z: người kiểm chứng tách riêng, theo nhiệm vụ
        return {"status": _g(gw.review, task_id, body.reviewer_worker, body.verdict, body.note)}

    @app.get("/gw3/tasks/{task_id}")
    def gw3_task(task_id: str, p=Depends(who("read", operator_ok=True))) -> dict:
        return _g(gw.task, task_id)

    @app.post("/gw3/reap")
    def gw3_reap(p=Depends(who("execute_approved", operator_ok=True))) -> dict:
        return {"requeued_or_blocked": gw.reap_expired()}

    @app.get("/gw3/status")
    def gw3_status(p=Depends(who("read", operator_ok=True))) -> dict:
        # HG 22:58Z: báo loại kho THỰC TẾ đang mở (đọc từ kết nối, không từ cấu hình) để 87783 xác minh loại Backend.
        that = {"gw3": "postgresql" if gw.db.pg else gw.db.loai,
                "sbt": None if sbt_store is None else sbt_store.engine.dialect.name}
        return {**gw.status(), "kho_thuc_te": {**that, "ben_vung": that == {"gw3": "postgresql", "sbt": "postgresql"}},
                "danh_muc_id": app.state.danh_muc_id}

    @app.get("/gw3/nang-luc")
    def gw3_nang_luc(p=Depends(who("read", operator_ok=True))) -> dict:
        """6788: bản đồ năng lực nhận việc của các Team SBT (chỉ đọc, không giao việc)."""
        from .gw3.nang_luc import ban_do
        return ban_do(disp)

    # ---------- 6788: cổng MCP bọc đúng các hàm /gw3 trên (HG 21/12/2026 05:48Z), tắt mặc định ----------
    if gw3_mcp is None:
        gw3_mcp = os.environ.get("CFPQ_GW3_MCP", "") == "1"
    if gw3_mcp and authz is not None:
        from .gw3 import mcp as _mcp
        from .gw3.tra_cuu import tra_cuu as _tra_cuu

        def _same_p(p):
            """Công cụ ghi cần đúng phạm vi execute_approved như đường HTTP gốc (cổng chỉ kiểm read khi vào)."""
            from .agent_auth import AuthError, require
            try:
                return require(p, "execute_approved")
            except AuthError as e:
                raise HTTPException(403, str(e)) from e

        _mcp.mount(app, principal=who("read"), goi={
            "nhan_viec": lambda p, x: gw3_heartbeat(p.agent, Gw3HeartbeatIn(**x), _same_p(p)),
            "xac_nhan_viec": lambda p, x: gw3_accept(x["task_id"], Gw3AcceptIn(worker_id=p.agent, fence=x["fence"]),
                                                     _same_p(p)),
            "tu_choi_viec": lambda p, x: gw3_decline(x["task_id"], Gw3AcceptIn(worker_id=p.agent, fence=x["fence"],
                                                                               ly_do=x.get("ly_do", "")), _same_p(p)),
            "gia_han": lambda p, x: gw3_renew(x["task_id"], Gw3RenewIn(worker_id=p.agent, fence=x["fence"]),
                                              _same_p(p)),
            "nop_ket_qua": lambda p, x: gw3_result(x["task_id"], Gw3ResultIn(worker_id=p.agent, fence=x["fence"],
                                                                             result=x.get("result"),
                                                                             error=x.get("error")), _same_p(p)),
            "xem_viec": lambda p, x: gw3_task(x["task_id"], p),
            "kiem_chung": lambda p, x: gw3_review(x["task_id"], Gw3ReviewIn(reviewer_worker=p.agent,
                                                                             verdict=x["verdict"],
                                                                             note=x.get("note", "")), _same_p(p)),
            # HUB 69 V9.0: tra cứu chỉ đọc (cổng đã kiểm phạm vi read khi vào), không cần execute_approved
            "tra_cuu_id": lambda p, x: _tra_cuu(x["id"], sbt_store),
        })

    # ---------- Công thức nâng cấp 87788 (hợp nhất 18/12/2026) ----------
    @app.get("/upgrade/formula", dependencies=[Depends(auth)])
    def upgrade_formula() -> dict:
        from .upgrade import DIMENSIONS, LAYERS, requirements
        return {"dimensions": DIMENSIONS, "layers": list(LAYERS),
                "levels": {L: requirements(L) for L in range(1, 10)}, "status": "DRAFT • SANDBOX_TRIAL v0.1"}

    @app.get("/upgrade/guard/{action}", dependencies=[Depends(auth)])
    def upgrade_guard(action: str, tests_before: bool | None = None, tests_after: bool | None = None) -> dict:
        from .upgrade import classify
        return classify(action, tests_before, tests_after)

    if upgrade_db is not None:
        from datetime import datetime, timezone

        if authz is None:
            raise ValueError("upgrade_db cần sbt_db (xác thực riêng từng tác nhân) — không mở sổ 87788 với token chung")
        app.state.upgrade = usvc

        def _agent(p):
            if p is None:
                raise HTTPException(403, "Thao tác sổ 87788 cần token riêng của tác nhân")
            return p

        def _u(fn, *a):
            try:
                return fn(*a)
            except ModelError as e:
                m = str(e)
                raise HTTPException(403 if ("quyền" in m or "độc lập" in m or "phân định" in m or "khoá" in m)
                                    else 422, m) from e

        @app.post("/upgrade/evidence")
        def up_evidence(body: dict[str, Any], p=Depends(who("propose"))) -> dict:
            return _u(usvc.submit_evidence, _agent(p), str(body.get("subject", "")), str(body.get("branch", "")),
                      str(body.get("dimension", "")), str(body.get("claim", "")),
                      str(body.get("artifact_sha256", "")), datetime.now(timezone.utc))

        @app.post("/upgrade/verify")
        def up_verify(body: dict[str, Any], p=Depends(who("verify_evidence"))) -> dict:
            return _u(usvc.verify, _agent(p), int(body.get("evidence_seq", 0)), str(body.get("layer", "")),
                      str(body.get("verdict", "")), datetime.now(timezone.utc), str(body.get("note", "")))

        @app.post("/upgrade/revoke")
        def up_revoke(body: dict[str, Any], p=Depends(who("revoke_evidence"))) -> dict:
            return _u(usvc.revoke, _agent(p), int(body.get("evidence_seq", 0)), str(body.get("reason", "")),
                      datetime.now(timezone.utc))

        @app.post("/upgrade/anchor")
        def up_anchor(body: dict[str, Any], x_hg_token: str = Header(default="")) -> dict:
            return _u(usvc.anchor, x_hg_token, str(body.get("witness", "")), datetime.now(timezone.utc))

        @app.get("/upgrade/profile/{subject}")
        def up_profile(subject: str, p=Depends(who("read", operator_ok=True))) -> dict:
            return usvc.profile(subject)

        @app.get("/upgrade/acceptance/{subject}")
        def up_acceptance(subject: str, p=Depends(who("read", operator_ok=True))) -> dict:
            return usvc.acceptance_status(subject)

        @app.get("/upgrade/integrity")
        def up_integrity(p=Depends(who("read", operator_ok=True))) -> dict:
            return usvc.integrity()

    return app


def han_muc_from_config(path: str | None = None) -> dict | None:
    """Khối "han_muc" trong cấu hình chung (mặc định config/sbt_mau.json của gói; CFPQ_HAN_MUC_CONFIG đổi tệp).
    Không có tệp hoặc không có khối → None (không giới hạn). Cấu hình sai → Gateway3 từ chối khởi động (fail-closed)."""
    import json
    f = pathlib.Path(path or os.getenv("CFPQ_HAN_MUC_CONFIG") or
                     pathlib.Path(__file__).resolve().parents[1] / "config" / "sbt_mau.json")
    if not f.is_file():
        return None
    return json.loads(f.read_text(encoding="utf-8")).get("han_muc")


def app_from_env() -> FastAPI:
    """Dựng Backend từ biến môi trường. Lô 16: chế độ kho bền vững (CFPQ_REQUIRE_PG=1 hoặc có kho PostgreSQL) đòi cả
    hai kho là PostgreSQL, không bao giờ rơi về SQLite tạm, và mặc định không DDL (quyền tối thiểu)."""
    from .kho_ben_vung import danh_gia, mac_dinh_migrate
    tt = danh_gia()
    if tt["loi_cau_hinh"]:
        raise RuntimeError(tt["loi_cau_hinh"])
    ben_vung = tt["che_do_ben_vung"]
    sbt_db = os.getenv("CFPQ_SBT_DB") or None
    # Khi bật Backend SBT qua biến môi trường, xác thực riêng từng tác nhân (P3) bật mặc định.
    return create_app(os.getenv("CFPQ_API_TOKEN"), os.getenv("CFPQ_GW3_DB") or ":memory:", sbt_db,
                      os.getenv("CFPQ_REPO_ROOT") or None,
                      hg_token=os.getenv("CFPQ_HG_TOKEN") or None,
                      legacy_shared_token=False,   # dịch vụ thật: không bao giờ dùng đường token chung cũ
                      upgrade_db=os.getenv("CFPQ_UPGRADE_DB") or None,
                      # CFPQ_GW3_MIGRATE=0: không bao giờ chạy DDL khi khởi động (migration riêng bằng owner)
                      gw3_migrate=mac_dinh_migrate(os.getenv("CFPQ_GW3_MIGRATE"), ben_vung),
                      # CFPQ_SBT_MIGRATE=0: kho SBT + token tác nhân trên PostgreSQL không chạy DDL (migrate_sbt_pg.py)
                      sbt_migrate=mac_dinh_migrate(os.getenv("CFPQ_SBT_MIGRATE"), ben_vung),
                      han_muc=han_muc_from_config(),
                      # Lô 24: kho bền chỉ dùng danh mục Registry 9397; chỉ ghi danh mục vào kho khi CFPQ_NAP_DANH_MUC=1
                      danh_muc=tt["danh_muc_id"],
                      nap_danh_muc=(os.getenv("CFPQ_NAP_DANH_MUC") == "1") if ben_vung else True,
                      # Lô 26: lô có chữ ký Human Governance; máy chủ chỉ giữ khóa CÔNG KHAI (không phải bí mật)
                      # Chống phát lại xuyên Local và Cloud: sổ lô nằm trong kho SBT dùng chung, nên chỉ mở cổng khi kho bền
                      # Khóa chỉ dùng được khi vân tay ghim trong mã (cfpq.lo_ky.HG_VAN_TAY_GHIM / ..._PHUC_HOI_GHIM); hàm áp tự lọc
                      hg_khoa_cong_khai=(os.getenv("CFPQ_HG_KHOA_CONG_KHAI") or None) if ben_vung else None,
                      hg_khoa_phuc_hoi=(os.getenv("CFPQ_HG_KHOA_PHUC_HOI") or None) if ben_vung else None,
                      hg_moi_truong=(os.getenv("CFPQ_HG_MOI_TRUONG") or None) if ben_vung else None)


def asgi_from_env():
    """Điểm gắn cho dịch vụ (services/forum/asgi.py): như app_from_env nhưng kho chưa sẵn sàng thì trả 503 có lý do
    thay vì làm sập cả Diễn đàn, và tự dựng lại khi kho trở lại (cfpq.kho_ben_vung.KhoBenVungApp)."""
    from .kho_ben_vung import KhoBenVungApp, danh_gia
    return KhoBenVungApp(app_from_env, danh_gia(),
                         thu_lai_s=float(os.getenv("CFPQ_KHO_THU_LAI_S", "15")))


class HgLotIn(BaseModel):
    lo_b64: str = Field(min_length=4, max_length=90_000)      # 64 KiB sau giải mã
    sig: str = Field(min_length=40, max_length=8192)


def b64_tai_lieu(s: str) -> bytes:
    import base64 as _b64
    import binascii
    try:
        return _b64.b64decode(s, validate=True)
    except (binascii.Error, ValueError) as e:
        raise HTTPException(422, "lo_b64 không phải base64") from e


def loi_lo_ky_http(fn, *a, **k):
    """QuaTanSuat → 429 (không audit), KhoLoChuaSan → 503, LoiLoKy → 403 (có audit)."""
    from .lo_ky import KhoLoChuaSan, LoiLoKy, QuaTanSuat
    try:
        return fn(*a, **k)
    except QuaTanSuat as e:
        raise HTTPException(429, str(e)) from e
    except KhoLoChuaSan as e:
        raise HTTPException(503, str(e)) from e
    except LoiLoKy as e:
        raise HTTPException(403, str(e)) from e


class IssueIn(BaseModel):
    agent: str = Field(min_length=1, max_length=128)
    sbt_id: str = Field(pattern=r"^[0-9]{1,256}$")
    branch: str = Field(pattern="^(6789|6788|6776)$")
    scopes: list[str] | None = None
    offline_reason: str = Field(default="", max_length=500)
    ttl_s: float | None = Field(default=None, gt=0)


class HgGrantIn(BaseModel):
    credential_id: str = Field(max_length=36)
    scope: str
    hg_ref: str = Field(max_length=256)
    role: str = Field(default="", max_length=16)
    mission_key: str = Field(default="", max_length=36)
    ttl_s: float | None = None


def _mount_agent_auth(app: FastAPI, auth, authz, hg_khoa_cong_khai: str | None = None,
                      hg_moi_truong: str | None = None, hg_khoa_phuc_hoi: str | None = None) -> None:
    from .agent_auth import AuthError
    from . import lo_ky as LK
    # Lô ký (bản 4): hàm áp nhận giá trị THÔ của biến môi trường và tự lọc theo ghim trong mã (cfpq.lo_ky.HG_VAN_TAY_GHIM ...)
    cfg = {"bien_ky": hg_khoa_cong_khai, "bien_ph": hg_khoa_phuc_hoi, "moi_truong": hg_moi_truong or "", "khoi_dong": None,
           "loi": None}
    ky_g, ph_g = LK._ghim(hg_khoa_cong_khai, hg_khoa_phuc_hoi)
    if cfg["moi_truong"] and (ky_g or ph_g):
        try:
            if LK.co_bang(authz.store.engine):        # mỗi lần khởi động ghi danh sách vân tay; đổi → cảnh báo; nhật ký lệnh hỏng → cảnh báo
                cfg["khoi_dong"] = LK.ghi_audit_khoi_dong(authz, hg_khoa_cong_khai, hg_khoa_phuc_hoi, cfg["moi_truong"])["su_kien"]
        except Exception as e:                        # không ghi được audit khởi động → đóng cổng lô ký, không đoán
            cfg.update(bien_ky=None, bien_ph=None, loi=f"không ghi được audit khởi động khóa ({type(e).__name__}) — đóng")
    app.state.hg_lo_ky = cfg

    def err(fn, *a, **k):
        try:
            return fn(*a, **k)
        except AuthError as e:
            raise HTTPException(403, str(e)) from e
        except ModelError as e:
            raise HTTPException(409, str(e)) from e

    @app.post("/auth/agents", dependencies=[Depends(auth)], status_code=201)
    def issue(body: IssueIn) -> dict:
        return err(authz.issue, body.agent, body.sbt_id, body.branch, body.scopes, body.offline_reason, body.ttl_s)

    @app.post("/auth/agents/{credential_id}/revoke", dependencies=[Depends(auth)])
    def revoke(credential_id: str) -> dict:
        return err(authz.revoke, credential_id)

    @app.post("/auth/hg-grants")
    def hg_grant(body: HgGrantIn, x_hg_token: str = Header(default="")) -> dict:
        """Cổng Human Governance riêng: chỉ nơi này thêm execute_approved / write_noncanonical."""
        if not authz.hg_token:
            raise HTTPException(503, "Cổng Human Governance chưa cấu hình (CFPQ_HG_TOKEN) — đóng")
        return err(authz.hg_grant, x_hg_token, body.credential_id, body.scope, body.hg_ref, body.role,
                   body.mission_key, body.ttl_s)

    @app.post("/auth/hg-lots", dependencies=[Depends(auth)])
    def hg_lot(body: HgLotIn) -> dict:
        """Lô có chữ ký Human Governance (cfp-lo-ky/1, Lô 26): thay cổng X-HG-Token. lo_b64 = base64 đúng từng byte lo.json
        anh đã ký; sig = nội dung lo.json.sig (SSHSIG). Máy chủ chỉ có khóa công khai. Sai → 403 (có audit);
        cổng chưa sẵn sàng (chưa có khóa, môi trường, bảng sổ, gói cryptography) → 503."""
        return loi_lo_ky_http(authz.ap_lo_ky, b64_tai_lieu(body.lo_b64), body.sig, cfg["bien_ky"], cfg["bien_ph"],
                              cfg["moi_truong"])

    @app.get("/auth/hg-lots/status", dependencies=[Depends(auth)])
    def hg_lot_status() -> dict:
        """Trạng thái cổng lô ký (không bí mật: vân tay khóa công khai)."""
        try:
            gh = LK.gioi_han_cho(authz.store.engine)
            tan_suat = {"toi_da_60s": gh.toi_da, "bi_chan": gh.bi_chan}
        except Exception as e:
            tan_suat = {"loi": str(e)}
        ky_g, ph_g = LK._ghim(cfg["bien_ky"], cfg["bien_ph"])
        bang = LK.co_bang(authz.store.engine)
        hl, canh_bao = {}, []
        if bang and cfg["moi_truong"]:
            with authz.store.engine.connect() as c:
                hl, _, canh_bao = LK.tap_khoa(c, ky_g, ph_g, cfg["moi_truong"])
        bo_qua = len(LK.doc_khoa_cong_khai(cfg["bien_ky"])) - len(ky_g) + len(LK.doc_khoa_cong_khai(cfg["bien_ph"])) - len(ph_g)
        return {"mo": bool(cfg["moi_truong"] and hl and bang and not cfg["loi"]), "moi_truong": cfg["moi_truong"],
                "khoa_ky_hieu_luc": sorted(hl), "khoa_ky_ghim": sorted(ky_g), "khoa_phuc_hoi_ghim": sorted(ph_g),
                "bo_qua_khong_ghim": bo_qua, "nhat_ky_dong_khong_hop_le": len(canh_bao), "bang_so": bang, "loi": cfg["loi"],
                "audit_khoi_dong": cfg["khoi_dong"], "tan_suat": tan_suat, "can_CFPQ_HG_TOKEN": False}

    @app.post("/auth/hg-key-commands", dependencies=[Depends(auth)])
    def hg_key_command(body: HgLotIn) -> dict:
        """Lệnh khóa cfp-lenh-khoa/1 (namespace cfp-hg-khoa@cfp.plus): khóa ký tự thu hồi / thay một khóa; khóa phục hồi
        (CFPQ_HG_KHOA_PHUC_HOI, ghim trong mã) thu hồi / thêm khóa ký. lo_b64 = base64 tệp lệnh, sig = tệp .sig."""
        return loi_lo_ky_http(authz.ap_lenh_khoa, b64_tai_lieu(body.lo_b64), body.sig, cfg["bien_ky"], cfg["bien_ph"],
                              cfg["moi_truong"])

    @app.post("/auth/hg-grants/{grant_id}/revoke")
    def hg_revoke(grant_id: str, x_hg_token: str = Header(default="")) -> dict:
        """Thu hồi một lần cấp quyền HG (giữ lịch sử). Cùng cổng X-HG-Token."""
        import hmac as _hmac
        if not authz.hg_token:
            raise HTTPException(503, "Cổng Human Governance chưa cấu hình (CFPQ_HG_TOKEN) — đóng")
        if not x_hg_token or not _hmac.compare_digest(x_hg_token, authz.hg_token):
            raise HTTPException(403, "X-HG-Token không hợp lệ")
        return err(authz.revoke_grant, grant_id)
