"""Siêu Bộ Tam • Team Siêu Bộ Tam • Tổng Team 111 — mô hình cấu trúc và bất biến 1 ID."""

from .invariants import check_registry
from .model import BRANCHES, CHAPTERS, TONG_TEAM_SIZE, Member, SieuBoTam, TeamSieuBoTam, TongTeam, spawn_mission_team

__all__ = ["BRANCHES", "CHAPTERS", "TONG_TEAM_SIZE", "Member", "SieuBoTam", "TeamSieuBoTam", "TongTeam",
           "check_registry", "spawn_mission_team"]
