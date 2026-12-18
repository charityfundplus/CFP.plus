"""Backend dùng chung của Công thức 87788 cho toàn hệ thống CFP+ (không riêng 6789).

Gắn kết: sổ tri thức bền vững (store.py) • Registry (ID hiện hữu + mã theo chỉ thị) • Gateway 3.0 (việc hỗ trợ
giữa ba nhánh) • Backend SBT (hồ sơ Siêu Bộ Tam, Team, Tổng Team 111) • danh tính và phân quyền tác nhân.

Chống lạm quyền:
  - Mỗi tác nhân có token riêng; chỉ lưu SHA256 của token, không lưu bản rõ.
  - Đăng ký/đổi quyền tác nhân và ghi neo chỉ bằng khoá Human Governance (CFPQ_HG_KEY). Tác nhân không tự cấp quyền.
  - Quyền theo năng lực: submit:<nhánh>, verify:<lớp>, revoke, execute:<module>, review.
  - Chống tự kiểm chứng: người kiểm không phải người nộp, không thuộc chủ thể, không thuộc nhóm xây dựng (6789/6788/6776).
  - Không có đường nào để tác nhân tự tạo HG_APPROVE hay tự nâng cấp vượt công thức.
Ngưỡng: v0.1 • SANDBOX_TRIAL — được phép thử nghiệm, chưa phải tiêu chuẩn chính thức.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import pathlib
import re
import secrets
from datetime import datetime

from ..core import ModelError
from .formula import profile, rollup, support_plan
from .ledger import BRANCHES, LAYERS
from .store import PersistentLedger

FORMULA_VERSION = "v0.1"
FORMULA_STATUS = "SANDBOX_TRIAL • chưa công nhận tiêu chuẩn chính thức"
BUILDER_GROUP = {"6789", "6788", "6776"}
_ROLE = re.compile(r"^(submit:(6789|6788|6776)|verify:(" + "|".join(LAYERS) + r")|revoke|review|execute:[a-z_]+)$")

AGENT_SCHEMA = """
CREATE TABLE IF NOT EXISTS agents(agent_id TEXT PRIMARY KEY, label TEXT NOT NULL, sbt_id TEXT NOT NULL,
  roles TEXT NOT NULL, token_sha256 TEXT NOT NULL UNIQUE, active INTEGER NOT NULL DEFAULT 1);
"""


def _hg(key: str) -> None:
    exp = os.getenv("CFPQ_HG_KEY", "")
    if not exp or not hmac.compare_digest(key or "", exp):
        raise ModelError("Cần khoá Human Governance — từ chối")


def load_registry(repo_root: str | pathlib.Path, governance_file: str | pathlib.Path | None = None) -> dict[str, str]:
    """ID dùng được: ID hiện hữu trong kho (nguồn 'repo') + mã theo chỉ thị (nguồn 'directive')."""
    from ..sbt import existing_ids
    reg = {i: "repo" for i in existing_ids.load(repo_root)}
    if governance_file:
        for code in json.loads(pathlib.Path(governance_file).read_text(encoding="utf-8"))["codes"]:
            reg.setdefault(code, "directive")
    return reg


class UpgradeService:
    def __init__(self, ledger_path: str | pathlib.Path, registry: dict[str, str], gateway=None):
        self.ledger = PersistentLedger(ledger_path)
        self.registry = registry
        self.gw = gateway
        self.ledger.db.executescript(AGENT_SCHEMA)

    # ---------- danh tính & phân quyền ----------
    def register_agent(self, hg_key: str, agent_id: str, label: str, sbt_id: str, roles: list[str]) -> str:
        _hg(hg_key)
        if sbt_id not in self.registry:
            raise ModelError(f"sbt_id {sbt_id!r} chưa có trong Registry/chỉ thị — không cấp mới")
        bad = [r for r in roles if not _ROLE.match(r)]
        if bad or not roles:
            raise ModelError(f"Quyền không hợp lệ: {bad}")
        token = secrets.token_urlsafe(32)
        self.ledger.db.execute(
            "INSERT INTO agents VALUES(?,?,?,?,?,1) ON CONFLICT(agent_id) DO UPDATE SET label=excluded.label, "
            "sbt_id=excluded.sbt_id, roles=excluded.roles, token_sha256=excluded.token_sha256, active=1",
            (agent_id, label, sbt_id, json.dumps(sorted(set(roles))), hashlib.sha256(token.encode()).hexdigest()))
        return token  # trả về một lần; không lưu bản rõ

    def deactivate_agent(self, hg_key: str, agent_id: str) -> None:
        _hg(hg_key)
        self.ledger.db.execute("UPDATE agents SET active=0 WHERE agent_id=?", (agent_id,))

    def auth(self, token: str) -> dict:
        h = hashlib.sha256((token or "").encode()).hexdigest()
        r = self.ledger.db.execute("SELECT agent_id,label,sbt_id,roles,active FROM agents WHERE token_sha256=?",
                                   (h,)).fetchone()
        if not r or not r[4]:
            raise ModelError("Token không hợp lệ hoặc tác nhân đã bị vô hiệu")
        return {"agent_id": r[0], "label": r[1], "sbt_id": r[2], "roles": set(json.loads(r[3]))}

    @staticmethod
    def _need(agent: dict, role: str) -> None:
        if role not in agent["roles"]:
            raise ModelError(f"Tác nhân {agent['agent_id']} không có quyền {role}")

    # ---------- nghiệp vụ ----------
    def submit_evidence(self, token: str, subject: str, branch: str, dimension: str, claim: str,
                        artifact_sha256: str, ts: datetime) -> dict:
        a = self.auth(token)
        self._need(a, f"submit:{branch}")
        if subject not in self.registry:
            raise ModelError(f"Chủ thể {subject!r} chưa có trong Registry/chỉ thị — không cấp mới")
        return self.ledger.add_evidence(subject, branch, dimension, claim, artifact_sha256, a["agent_id"], ts)

    def verify(self, token: str, evidence_seq: int, layer: str, verdict: str, ts: datetime, note: str = "") -> dict:
        a = self.auth(token)
        self._need(a, f"verify:{layer}")
        ev = self.ledger.get(evidence_seq)
        if a["sbt_id"] in BUILDER_GROUP:
            raise ModelError("Không độc lập: tác nhân thuộc nhóm xây dựng 6789/6788/6776")
        if ev.get("kind") == "EVIDENCE" and a["sbt_id"] == ev["subject"]:
            raise ModelError("Không độc lập: tác nhân thuộc chủ thể")
        return self.ledger.verify(evidence_seq, a["agent_id"], a["sbt_id"], layer, verdict, ts, note)

    def revoke(self, token: str, evidence_seq: int, reason: str, ts: datetime) -> dict:
        a = self.auth(token)
        self._need(a, "revoke")
        return self.ledger.revoke(evidence_seq, a["agent_id"], reason, ts)

    def anchor(self, hg_key: str, witness: str, ts: datetime) -> dict:
        _hg(hg_key)
        return self.ledger.anchor(witness, ts)

    def profile(self, subject: str, push_support: bool = True) -> dict:
        p = profile(self.ledger, subject)
        plan = support_plan(p)
        pushed = []
        if push_support and self.gw is not None:
            for s in plan:
                pushed.append(self.gw.submit("selftest", subject, {"seed": 1, "params": s}, idem_key=s["idem_key"],
                                             branch=s["mentor_branch"]))
        return {**p, "support_plan": plan, "support_tasks": pushed,
                "formula": {"version": FORMULA_VERSION, "status": FORMULA_STATUS}}

    def team_profile(self, team) -> dict:
        """1 Team SBT: hồ sơ Siêu Bộ Tam + quy mô Team SBT hỗ trợ từng nhánh."""
        team.validate()
        return {**self.profile(team.sbt.id, push_support=False),
                "support_team_size": {b: len(team.support[b]) for b in BRANCHES}}

    def tong_team_rollup(self, tong_team, existing: set[str] | None = None) -> dict:
        tong_team.validate(existing)
        from ..sbt.model import CHAPTER_GROUP
        subs = [t.sbt.id for t in tong_team.teams]
        return {**rollup(self.ledger, subs, group_of=lambda s: CHAPTER_GROUP[s[0]]),
                "formula": {"version": FORMULA_VERSION, "status": FORMULA_STATUS}}

    def integrity(self, external_anchors=None) -> dict:
        return self.ledger.integrity(external_anchors)
