"""Worker V2: poll Task Queue theo Team, giới hạn concurrency từ config.
Chạy: SITE=local TEAM=muse_6873 python3 worker.py  (cần temporalio hiện hữu trên máy đích)"""
import asyncio, os
from config import load_config, server_address

async def main():
    cfg = load_config()
    if cfg.get("observe_only", True):
        raise SystemExit("observe_only=true: chưa chạy Worker V2 (chờ 505 duyệt). Không đụng Temporal/Worker đang chạy.")
    site = os.environ.get("SITE", "local"); team = os.environ.get("TEAM", "muse_6873")
    try:
        from temporalio.client import Client
        from temporalio.worker import Worker
    except ImportError:
        raise SystemExit("Chưa có temporalio trên máy này — dùng SDK hiện hữu Lenovo/VPS, không cài trùng")
    import gw3_bridge
    from activities import _gw, worker_id
    gw3_bridge.register(cfg, _gw(cfg), worker_id(cfg), ["selftest"])
    from workflows import TacPhamWorkflow
    from activities import xu_ly_buoc, chuyen_kiem_chung
    client = await Client.connect(server_address(cfg, site),
                                  namespace=cfg["temporal"]["namespace"],
                                  identity=f"{cfg['temporal']['identity_prefix']}-{site}-{team}")
    worker = Worker(client, task_queue=cfg["task_queues"][team],
                    workflows=[TacPhamWorkflow], activities=[xu_ly_buoc, chuyen_kiem_chung],
                    max_concurrent_activities=cfg["worker"]["max_concurrent_activities"],
                    max_concurrent_workflow_tasks=cfg["worker"]["max_concurrent_workflow_tasks"])
    await worker.run()

if __name__ == "__main__":
    asyncio.run(main())
