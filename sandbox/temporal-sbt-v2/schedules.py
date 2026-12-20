"""Schedule báo cáo giờ + rà soát Registry, mặc định paused chờ 505 duyệt."""
def schedule_specs(cfg):
    """Mỗi lịch chạy trên hàng việc của Team sở hữu (khoá `team` trong schedules, tên trong task_queues), để việc
    kiểm trượt quay về đúng Team (87783 b8). Thiếu `team` thì giữ hàng việc điều phối 505 như trước.
    Vẫn namespace default; chỉ phân luồng bằng Task Queue."""
    out = []
    for name, s in cfg["schedules"].items():
        team = s.get("team", "dieu_phoi_505")
        if team not in cfg["task_queues"]:
            raise ValueError(f"lịch {name}: team {team!r} không có trong task_queues")
        out.append({"id": f"cfp-{name}", "cron": s["cron"], "timezone": s["timezone"], "paused": s["paused"],
                    "team": team, "task_queue": cfg["task_queues"][team]})
    return out

def schedule_payload(cfg, spec):
    """Payload Schedule mang task_queue để việc kiểm trượt chuyển đúng hàng việc (87783 n1, b7)."""
    return {"schedule": spec["id"], "idempotency_key": spec["id"], "owner_sbt": cfg["gw3"]["worker_sbt"],
            "retry": cfg["retry"], "task_queue": spec["task_queue"]}

async def ensure_schedules(client, cfg):  # cần temporalio trên máy đích
    from temporalio.client import (Schedule, ScheduleActionStartWorkflow,
                                   ScheduleSpec, ScheduleState)
    from workflows import TacPhamWorkflow
    for spec in schedule_specs(cfg):
        await client.create_schedule(spec["id"], Schedule(
            action=ScheduleActionStartWorkflow(TacPhamWorkflow.run, schedule_payload(cfg, spec),
                                               id=spec["id"], task_queue=spec["task_queue"]),
            spec=ScheduleSpec(cron_expressions=[spec["cron"]]),
            state=ScheduleState(paused=spec["paused"])))
