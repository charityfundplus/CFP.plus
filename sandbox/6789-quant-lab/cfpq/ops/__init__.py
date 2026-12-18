"""Tự vận hành: chu kỳ định vị → phân công → phối hợp → kiểm tra → tích luỹ → phát hiện lỗi → phục hồi → nâng cấp."""

from .orchestrator import format_report, locate, run_cycle

__all__ = ["format_report", "locate", "run_cycle"]
