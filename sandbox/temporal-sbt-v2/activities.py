"""Activity V2: mỗi bước đi qua Gateway 3.0 hiện hữu (gw3_bridge), không dùng kho lease riêng.
Việc thật là module có sẵn của Gateway 3.0 (cfpq.gw3.worker.KINDS), không còn NotImplementedError."""
import os
import gw3_bridge
try:
    from temporalio import activity
    HAS_TEMPORAL = True
except ImportError:
    HAS_TEMPORAL = False

_GW = {}


def _gw(cfg):
    if "gw" not in _GW:
        _GW["gw"] = gw3_bridge.open_gateway(cfg)
    return _GW["gw"]


def worker_id(cfg):
    return f"{cfg['temporal']['identity_prefix']}-{os.environ.get('SITE', 'local')}-{os.environ.get('TEAM', 'muse_6873')}"


if HAS_TEMPORAL:
    from config import load_config

    @activity.defn(name="xu_ly_buoc")
    async def xu_ly_buoc(payload: dict) -> dict:
        cfg = load_config()
        payload = gw3_bridge.with_task_queue(payload, activity.info().task_queue)   # 87783 n1
        r = gw3_bridge.run_step(_gw(cfg), payload, worker_id(cfg), gw3_bridge.executor_for(cfg, payload["kind"]),
                                renew_every_s=float(cfg["gw3"]["renew_every_s"]),
                                exec_for=lambda k: gw3_bridge.executor_for(cfg, k))
        if gw3_bridge.failed_review(r):   # việc đã bị kiểm trượt: dừng workflow, không đi tiếp, không thử lại
            from temporalio.exceptions import ApplicationError
            # 505 (20/12 21:14Z, mục 3): dừng, ghi rõ nguyên nhân, chuyển về Team phụ trách sửa rồi kiểm lại.
            ve = gw3_bridge.handoff_info(_gw(cfg), r, payload)
            raise ApplicationError(f"REVIEWED_FAIL: việc {ve['task_id']} bị kiểm trượt — chuyển về Team phụ trách "
                                   f"(SBT {ve['owner_sbt']}, hàng việc {ve['task_queue']}) sửa rồi gửi lại để kiểm lại",
                                   ve, type="ReviewedFail", non_retryable=True)
        if not gw3_bridge.finished(r):   # lease_lost, chưa nhận được việc, việc còn ở nơi khác → thử lại
            raise RuntimeError(f"{gw3_bridge.NOT_FINISHED_IS_ERROR}: {r['status']} {r.get('detail', '')}")
        return r

    @activity.defn(name="chuyen_kiem_chung")
    async def chuyen_kiem_chung(payload: dict) -> dict:
        # Không gửi đi đâu: kết quả nằm ở trạng thái REVIEW_REQUIRED của Gateway 3.0 cho 87783 xem.
        return {"status": "cho_87783", "idempotency_key": payload.get("idempotency_key")}
