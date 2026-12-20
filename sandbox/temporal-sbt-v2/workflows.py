"""Workflow Temporal V2. Logic thuần tách để test không cần server."""
try:
    from temporalio import workflow
    from temporalio.common import RetryPolicy
    HAS_TEMPORAL = True
except ImportError:
    HAS_TEMPORAL = False

DEFAULT_RETRY = {"initial_interval_s": 2, "backoff_coefficient": 2.0, "maximum_attempts": 5,
                 "non_retryable": ["ValidationError", "RegistryMissingId"]}


def retry_of(payload):
    """Payload thiếu retry (ví dụ từ Schedule) thì dùng mặc định, không lỗi KeyError."""
    return {**DEFAULT_RETRY, **(payload.get("retry") or {})}


def steps_of(payload):
    """Danh sách bước: mỗi bước là một kind có sẵn trong Gateway 3.0; mặc định chỉ selftest."""
    return list(payload.get("steps") or ["selftest"])


def step_payload(payload, i, kind, task_queue):
    """Payload của bước i: khoá riêng từng bước và tên hàng việc của workflow (87783 n1, b7)."""
    return {**payload, "kind": kind, "idempotency_key": f"{payload['idempotency_key']}-{i}-{kind}",
            "task_queue": payload.get("task_queue") or task_queue}


if HAS_TEMPORAL:
    from datetime import timedelta

    @workflow.defn
    class TacPhamWorkflow:
        @workflow.run
        async def run(self, payload: dict) -> dict:
            r = retry_of(payload)
            pol = RetryPolicy(initial_interval=timedelta(seconds=r["initial_interval_s"]),
                              backoff_coefficient=r["backoff_coefficient"], maximum_attempts=r["maximum_attempts"],
                              non_retryable_error_types=r["non_retryable"])
            ket_qua = {}
            tq = workflow.info().task_queue
            for i, kind in enumerate(steps_of(payload)):
                step = step_payload(payload, i, kind, tq)
                ket_qua[f"{i}-{kind}"] = await workflow.execute_activity(
                    "xu_ly_buoc", step, start_to_close_timeout=timedelta(minutes=30), retry_policy=pol)
            ket_qua["kiem_chung_87783"] = await workflow.execute_activity(
                "chuyen_kiem_chung", payload, start_to_close_timeout=timedelta(minutes=5), retry_policy=pol)
            return ket_qua
