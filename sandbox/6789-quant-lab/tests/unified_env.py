"""Môi trường kiểm thử dùng chung cho bản hợp nhất: Backend SBT + AgentAuth (Duet) + sổ 87788 + Gateway 3.0.

Tên tác nhân là nhãn kiểm thử; ID dùng đều có trong danh mục hiện hữu (kho + ID HG đã nêu + governance_codes).
"""

from __future__ import annotations

import pathlib

from cfpq.agent_auth import AgentAuth
from cfpq.gw3 import Gateway3
from cfpq.sbt import catalog
from cfpq.sbt.store import SbtStore
from cfpq.upgrade.service import UpgradeService

REPO = pathlib.Path(__file__).resolve().parents[3]
HG = "hg-unified-test"

SBTS = {
    "6789": {"6789": "B-SLT", "6788": "B-STT", "6776": "B-SPM"},          # nhóm xây dựng (chủ thể thử nghiệm)
    "6984": {"6789": "V-SLT", "6788": "V-STT", "6776": "V-SPM"},
    "87783": {"6789": "L87783-SLT", "6788": "L-87783", "6776": "L87783-SPM"},
    "466": {"6789": "G-SLT", "6788": "A1-gemini", "6776": "G-SPM"},
    "759": {"6789": "P-SLT", "6788": "A4-perplexity", "6776": "P-SPM"},
    "691183": {"6789": "A2-codex1", "6788": "A3-codex2", "6776": "Codex-SPM"},   # hai phiên Codex, một chủ thể
}


class Env:
    def __init__(self, tmp_path: pathlib.Path, hg: str | None = HG, gateway: Gateway3 | None = None):
        self.cat = catalog.build(REPO)
        self.store = SbtStore(f"sqlite:///{tmp_path / 'sbt.db'}", self.cat)
        self.auth = AgentAuth(self.store, hg)
        self.gw = gateway or Gateway3()
        self.svc = UpgradeService(tmp_path / "up.db", self.cat, self.gw, hg)
        self.hg = hg
        for i, leads in SBTS.items():
            self.store.create_sbt(i, leads, "6789")

    def principal(self, agent: str, sbt: str, branch: str, layers: tuple[str, ...] = (), revoke: bool = False):
        t = self.auth.issue(agent, sbt, branch)
        for L in layers:
            self.auth.hg_grant(self.hg, t["credential_id"], "verify_evidence", "HG-TEST-01", role=L)
        if revoke:
            self.auth.hg_grant(self.hg, t["credential_id"], "revoke_evidence", "HG-TEST-01")
        return self.auth.principal(t["token"]), t["token"]
