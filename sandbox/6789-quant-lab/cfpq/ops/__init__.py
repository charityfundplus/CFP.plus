"""Tự vận hành và 505 • Điều phối, tự giám sát do CFP+ làm chủ (SANDBOX). Không phụ thuộc n8n, Render, Cloudflare hay
Google Cloud.

- orchestrator: chu kỳ định vị → phân công → phối hợp → kiểm tra → tích luỹ → phát hiện lỗi → phục hồi → nâng cấp.
- knowledge.OpsStore: sự cố, tri thức, đề xuất nâng cấp, nhật ký nối chuỗi băm (SQLite một tệp).
- monitor.Monitor: tự kiểm tra Gateway 3.0 + Backend SBT, tự khôi phục an toàn chỉ trong Sandbox, sinh đề xuất chờ HG.
- dashboard: bảng điều phối web nhẹ `/ops/` trên Backend chung.
- app.attach_ops / app.app_from_env: gắn vào ứng dụng Backend sẵn có (không tạo lõi thứ hai).
"""

from .knowledge import OpsError, OpsStore
from .monitor import ACTIONS, Monitor
from .orchestrator import format_report, locate, run_cycle

__all__ = ["ACTIONS", "Monitor", "OpsError", "OpsStore", "format_report", "locate", "run_cycle"]
