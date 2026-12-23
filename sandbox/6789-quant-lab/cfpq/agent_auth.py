"""P3 • Xác thực riêng từng tác nhân + phạm vi quyền (scope) theo quyết định Human Governance 17/12/2026.

Quyết định (nguyên văn tinh thần): mặc định quyền tối thiểu — `read`, `propose`; `offline_access` chỉ khi cần thiết;
`execute_approved` và `write_noncanonical` phải được kiểm soát riêng theo Human Governance.

Cách làm trong mã:
  • Mỗi tác nhân có token riêng, gắn cố định với (tác nhân, Siêu Bộ Tam, nhánh). Token chỉ hiện một lần lúc cấp;
    CSDL chỉ lưu SHA256 của token. Nhánh thao tác lấy từ token, không tin header tự khai.
  • Cấp token (operator, dùng CFPQ_API_TOKEN): chỉ được `read`, `propose`, và `offline_access` khi có lý do.
    Xin `execute_approved` / `write_noncanonical` ở đây bị từ chối.
  • `execute_approved` / `write_noncanonical` chỉ thêm được qua cổng Human Governance riêng: header `X-HG-Token`
    so với CFPQ_HG_TOKEN (khác CFPQ_API_TOKEN) + mã tham chiếu phê duyệt `hg_ref`. Thiếu CFPQ_HG_TOKEN → cổng đóng (503).
  • Token thường sống 1 giờ; có `offline_access` sống tối đa 7 ngày (ADDENDUM-12 điểm 3, giới hạn trong mã).
    Thu hồi = đánh dấu `revoked`, không xoá.
  • Mỗi tác nhân chỉ một token còn hiệu lực cho mỗi Siêu Bộ Tam: cấp mới thì thu hồi token cũ (và quyền HG gắn
    với nó); tối đa TOKEN_ISSUE_MAX lần cấp trong TOKEN_ISSUE_WINDOW_S cho mỗi (tác nhân, Siêu Bộ Tam).
  • Rời Team = mất quyền: đổi Team mà bỏ ai ra thì thu hồi token và quyền nhiệm vụ của người đó trong cùng giao
    dịch; mỗi lần gọi đều kiểm tác nhân còn thuộc nhánh (người dẫn dắt hoặc thành viên Team gốc).
  • Mọi cấp, nâng quyền, thu hồi ghi vào chuỗi kiểm toán của Backend SBT.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import uuid
from dataclasses import dataclass

from sqlalchemy import Boolean, Float, ForeignKey, String, Text, func, select
from sqlalchemy.orm import Mapped, mapped_column

from .core import ModelError
from .sbt.store import Base, SbtStore, StoreError

SCOPES = ("read", "propose", "offline_access", "execute_approved", "write_noncanonical",
          "verify_evidence", "revoke_evidence")
DEFAULT_SCOPES = ("read", "propose")
# Hợp nhất 18/12/2026 (phương án A): quyền kiểm chứng/thu hồi bằng chứng của Công thức 87788 cũng chỉ cấp qua cổng HG.
HG_SCOPES = ("execute_approved", "write_noncanonical", "verify_evidence", "revoke_evidence")
# Dấu nội bộ cho cfpq.lo_ky: lô / lệnh đã qua chữ ký Human Governance và mọi điều kiện. Chỉ là một đối tượng Python trong tiến trình;
# header X-HG-Token luôn là chuỗi nên không bao giờ trùng (so bằng "is"). Không route nào truyền được giá trị này.
DA_XAC_MINH_LO_KY = object()
EVIDENCE_LAYERS = ("code", "test", "data", "domain", "safety", "ethics")   # = cfpq.upgrade.ledger.LAYERS
TTL_DEFAULT_S = 3600.0
TTL_OFFLINE_MAX_S = 7 * 86400.0             # ADDENDUM-12 điểm 3: tối đa 7 ngày
EXEC_ROLES = ("executor", "reviewer")          # tách người thực hiện và người kiểm chứng (HG 17/12/2026 22:30Z)
TTL_EXEC_DEFAULT_S = 86400.0                   # quyền execute_approved mặc định 24 giờ
TTL_EXEC_MAX_S = 7 * 86400.0                   # tối đa 7 ngày, cấp lại khi cần
TOKEN_ISSUE_WINDOW_S = 86400.0                 # ADDENDUM-12 điểm 4: cửa sổ đếm số lần cấp token
TOKEN_ISSUE_MAX = 5                            # số lần cấp tối đa cho một (tác nhân, Siêu Bộ Tam) trong cửa sổ trên


class AuthError(ModelError):
    pass


class AgentCredential(Base):
    __tablename__ = "agent_credential"
    credential_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    token_sha256: Mapped[str] = mapped_column(String(64), unique=True)
    agent: Mapped[str] = mapped_column(String(128))
    sbt_id: Mapped[str] = mapped_column(ForeignKey("sbt.id"))
    branch: Mapped[str] = mapped_column(String(4))
    scopes: Mapped[str] = mapped_column(Text)
    offline_reason: Mapped[str] = mapped_column(String(500), default="")
    expires: Mapped[float] = mapped_column(Float)
    created: Mapped[float] = mapped_column(Float)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)


class HgGrant(Base):
    __tablename__ = "agent_hg_grant"
    grant_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    credential_id: Mapped[str] = mapped_column(ForeignKey("agent_credential.credential_id"))
    scope: Mapped[str] = mapped_column(String(32))
    hg_ref: Mapped[str] = mapped_column(String(256))
    ts: Mapped[float] = mapped_column(Float)
    role: Mapped[str] = mapped_column(String(16), default="")          # executor | reviewer (execute_approved)
    mission_key: Mapped[str] = mapped_column(String(36), default="")   # nhiệm vụ được phép (execute_approved)
    expires: Mapped[float] = mapped_column(Float, default=0.0)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)


@dataclass(frozen=True)
class Principal:
    credential_id: str
    agent: str
    sbt_id: str
    branch: str
    scopes: frozenset[str]
    grants: tuple = ()        # (scope, role, mission_key, expires) còn hiệu lực

    def missions(self, role: str) -> frozenset[str]:
        """Nhiệm vụ mà tác nhân được execute_approved với vai trò `role` (executor | reviewer)."""
        return frozenset(m for sc, r, m, _ in self.grants if sc == "execute_approved" and r == role)

    def evidence_layers(self) -> frozenset[str]:
        """Các lớp bằng chứng mà tác nhân được Human Governance cho kiểm chứng (còn hiệu lực)."""
        return frozenset(r for sc, r, _, _ in self.grants if sc == "verify_evidence")


def _h(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class AgentAuth:
    def __init__(self, store: SbtStore, hg_token: str | None):
        self.store = store
        self.hg_token = hg_token
        if getattr(store, "no_ddl", False):          # PostgreSQL, tài khoản vận hành: bảng token do migration owner tạo
            from .sbt.store import require_schema
            require_schema(store.engine, (AgentCredential.__tablename__, HgGrant.__tablename__))
        else:
            Base.metadata.create_all(store.engine)
            from .lo_ky import tao_bang                    # SQLite / có quyền DDL: sổ lô ký (PostgreSQL vận hành: migration owner)
            tao_bang(store.engine)
        store.team_hooks.append(self._on_team_removed)

    def ap_lo_ky(self, lo: bytes, chu_ky: str, bien_ky: str | None, bien_ph: str | None, moi_truong: str) -> dict:
        """Lô có chữ ký Human Governance (cfp-lo-ky/1): không cần CFPQ_HG_TOKEN. bien_*: giá trị THÔ của biến môi trường. Xem cfpq.lo_ky."""
        from .lo_ky import ap_lo_ky
        return ap_lo_ky(self, lo, chu_ky, bien_ky, bien_ph, moi_truong)

    def ap_lenh_khoa(self, lenh: bytes, chu_ky: str, bien_ky: str | None, bien_ph: str | None, moi_truong: str) -> dict:
        """Lệnh khóa cfp-lenh-khoa/1: thu hồi, thay khóa, khóa phục hồi. Xem cfpq.lo_ky."""
        from .lo_ky import ap_lenh_khoa
        return ap_lenh_khoa(self.store.engine, lenh, chu_ky, bien_ky, bien_ph, moi_truong, auth=self)

    # ---------- thu hồi trong cùng giao dịch ----------
    def _revoke_cred(self, s, c: AgentCredential, reason: str) -> None:
        c.revoked = True
        grants = [g.grant_id for g in s.scalars(select(HgGrant).where(
            HgGrant.credential_id == c.credential_id, HgGrant.revoked.is_(False)))]
        for g in s.scalars(select(HgGrant).where(HgGrant.grant_id.in_(grants))):
            g.revoked = True
        self.store._audit(s, "AGENT_TOKEN_REVOKED", c.sbt_id, c.branch,
                          {"credential_id": c.credential_id, "reason": reason, "grants_revoked": sorted(grants)})

    def _on_team_removed(self, s, sbt_id: str, scope: str, removed: set) -> None:
        """ADDENDUM-12 điểm 2. Rời Team gốc: thu hồi mọi token còn hiệu lực của người đó ở nhánh đó (kèm quyền HG).
        Rời Team nhiệm vụ: thu hồi quyền execute_approved gắn với nhiệm vụ đó của người đó."""
        from .sbt.store import BASE_SCOPE
        for branch, agent in sorted(removed):
            creds = list(s.scalars(select(AgentCredential).where(
                AgentCredential.agent == agent, AgentCredential.sbt_id == sbt_id,
                AgentCredential.branch == branch, AgentCredential.revoked.is_(False))))
            if scope == BASE_SCOPE:
                for c in creds:
                    self._revoke_cred(s, c, "roi_team")
                continue
            for c in creds:
                for g in s.scalars(select(HgGrant).where(
                        HgGrant.credential_id == c.credential_id, HgGrant.mission_key == scope,
                        HgGrant.revoked.is_(False))):
                    g.revoked = True
                    self.store._audit(s, "HG_GRANT_REVOKED", sbt_id, branch,
                                      {"grant_id": g.grant_id, "reason": "roi_team_nhiem_vu", "mission_key": scope})

    def issue(self, agent: str, sbt_id: str, branch: str, scopes: list[str] | None = None,
              offline_reason: str = "", ttl_s: float | None = None) -> dict:
        scopes = list(dict.fromkeys(scopes or DEFAULT_SCOPES))
        bad = set(scopes) - set(SCOPES)
        if bad:
            raise AuthError(f"Scope không tồn tại: {sorted(bad)}")
        if set(scopes) & set(HG_SCOPES):
            raise AuthError(f"{sorted(set(scopes) & set(HG_SCOPES))} chỉ cấp qua cổng Human Governance riêng")
        if "offline_access" in scopes and len(offline_reason.strip()) < 10:
            raise AuthError("offline_access chỉ cấp khi cần thiết: ghi lý do (≥ 10 ký tự)")
        if not self.store.agent_in_branch(sbt_id, branch, agent):
            raise AuthError(f"{agent} không phải người dẫn dắt hay thành viên nhánh {branch} của {sbt_id}")
        cap = TTL_OFFLINE_MAX_S if "offline_access" in scopes else TTL_DEFAULT_S
        ttl = min(ttl_s or cap, cap)
        token = "cfpa_" + secrets.token_urlsafe(32)
        cid = str(uuid.uuid4())
        now = self.store.clock()
        # CHƯA KIỂM TRONG MÃ: việc Human Governance duyệt từng token cho SI AI bên ngoài (ChatGPT, Gemini…).
        # Mã không phân biệt tác nhân nội bộ hay bên ngoài; điều kiện này nằm ở thủ tục của người giữ CFPQ_API_TOKEN.
        with self.store._tx() as s:
            recent = s.scalar(select(func.count()).select_from(AgentCredential).where(
                AgentCredential.agent == agent, AgentCredential.sbt_id == sbt_id,
                AgentCredential.created > now - TOKEN_ISSUE_WINDOW_S)) or 0
            if recent >= TOKEN_ISSUE_MAX:
                raise AuthError(f"{agent} đã được cấp {recent} token cho {sbt_id} trong 24 giờ "
                                f"(tối đa {TOKEN_ISSUE_MAX}) — cấp thêm cần Human Governance xem xét")
            for old in s.scalars(select(AgentCredential).where(
                    AgentCredential.agent == agent, AgentCredential.sbt_id == sbt_id,
                    AgentCredential.revoked.is_(False))):
                self._revoke_cred(s, old, "cap_moi_thay_the")      # một token còn hiệu lực / tác nhân / SBT
            s.add(AgentCredential(credential_id=cid, token_sha256=_h(token), agent=agent, sbt_id=sbt_id,
                                  branch=branch, scopes=json.dumps(sorted(scopes)), offline_reason=offline_reason,
                                  expires=now + ttl, created=now))
            self.store._audit(s, "AGENT_TOKEN_ISSUED", sbt_id, branch,
                              {"credential_id": cid, "agent": agent, "scopes": sorted(scopes), "ttl_s": ttl})
        return {"credential_id": cid, "token": token, "agent": agent, "sbt_id": sbt_id, "branch": branch,
                "scopes": sorted(scopes), "expires": now + ttl, "note": "Token chỉ hiện một lần."}

    def hg_grant(self, supplied_hg_token: str, credential_id: str, scope: str, hg_ref: str,
                 role: str = "", mission_key: str = "", ttl_s: float | None = None) -> dict:
        """execute_approved: bắt buộc vai trò (executor | reviewer), đúng 1 nhiệm vụ, có thời hạn (≤ 7 ngày).
        Người thực hiện phải thuộc Siêu Bộ Tam sở hữu nhiệm vụ; người kiểm chứng phải thuộc Siêu Bộ Tam khác;
        một tác nhân không giữ cả hai vai trò trên cùng nhiệm vụ."""
        if supplied_hg_token is DA_XAC_MINH_LO_KY:          # lối vào lô ký (cfpq.lo_ky): không cần CFPQ_HG_TOKEN
            return self._cap_noi_bo(credential_id, scope, hg_ref, role=role, mission_key=mission_key, ttl_s=ttl_s)
        if not self.hg_token:
            raise AuthError("Cổng Human Governance chưa cấu hình (CFPQ_HG_TOKEN) — đóng")
        if not isinstance(supplied_hg_token, str) or not supplied_hg_token or \
                not hmac.compare_digest(supplied_hg_token, self.hg_token):
            raise AuthError("X-HG-Token không hợp lệ")
        return self._cap_noi_bo(credential_id, scope, hg_ref, role=role, mission_key=mission_key, ttl_s=ttl_s)

    def _cap_noi_bo(self, credential_id: str, scope: str, hg_ref: str, role: str = "", mission_key: str = "",
                    ttl_s: float | None = None) -> dict:
        """Cấp quyền HG sau khi lối vào đã xác minh Human Governance (X-HG-Token cũ, hoặc lô có chữ ký: cfpq.lo_ky).
        Không có route nào gọi thẳng hàm này. Luật tách người, SBT nhiệm vụ, thời hạn ≤ 7 ngày giữ nguyên."""
        if scope not in HG_SCOPES:
            raise AuthError(f"Cổng này chỉ cấp {HG_SCOPES}")
        if len(hg_ref.strip()) < 3:
            raise AuthError("Thiếu mã tham chiếu phê duyệt Human Governance (hg_ref)")
        now = self.store.clock()
        mission_sbt = None
        if scope == "execute_approved":
            if role not in EXEC_ROLES:
                raise AuthError(f"execute_approved phải ghi vai trò {EXEC_ROLES} (tách thực hiện và kiểm chứng)")
            if not mission_key:
                raise AuthError("execute_approved phải giới hạn theo một nhiệm vụ (mission_key)")
            try:
                mission_sbt = self.store.get_mission(mission_key)["sbt_id"]
            except ModelError as e:
                raise AuthError(f"Không có nhiệm vụ {mission_key}") from e
            ttl = TTL_EXEC_DEFAULT_S if ttl_s is None else float(ttl_s)
            if not 0 < ttl <= TTL_EXEC_MAX_S:
                raise AuthError("Thời hạn execute_approved phải trong (0, 7 ngày]")
        elif scope == "verify_evidence":
            # role = lớp kiểm chứng được phép; mỗi lớp một lần cấp; có thời hạn như execute_approved
            if role not in EVIDENCE_LAYERS:
                raise AuthError(f"verify_evidence phải ghi lớp kiểm chứng {EVIDENCE_LAYERS}")
            if mission_key:
                raise AuthError("verify_evidence không gắn nhiệm vụ")
            ttl = TTL_EXEC_DEFAULT_S if ttl_s is None else float(ttl_s)
            if not 0 < ttl <= TTL_EXEC_MAX_S:
                raise AuthError("Thời hạn verify_evidence phải trong (0, 7 ngày]")
        elif scope == "revoke_evidence":
            if role or mission_key:
                raise AuthError("revoke_evidence không có vai trò hay nhiệm vụ")
            ttl = TTL_EXEC_DEFAULT_S if ttl_s is None else float(ttl_s)
            if not 0 < ttl <= TTL_EXEC_MAX_S:
                raise AuthError("Thời hạn revoke_evidence phải trong (0, 7 ngày]")
        elif role or mission_key:
            raise AuthError("Vai trò và nhiệm vụ chỉ dùng cho execute_approved / verify_evidence")
        elif ttl_s is not None:
            # write_noncanonical có hạn riêng khi lối vào đưa ttl_s (lô ký: min(ttl_s, hạn lô − giờ CSDL)), không lấy hạn token
            ttl = float(ttl_s)
            if not 0 < ttl <= TTL_EXEC_MAX_S:
                raise AuthError("Thời hạn write_noncanonical phải trong (0, 7 ngày]")
        else:
            ttl = None
        with self.store._tx() as s:
            c = s.get(AgentCredential, credential_id)
            if c is None or c.revoked or c.expires <= now:
                raise AuthError("Không có credential này, đã hết hạn hoặc đã thu hồi")
            if not self.store._in_branch(s, c.sbt_id, c.branch, c.agent):
                raise AuthError(f"{c.agent} không còn thuộc nhánh {c.branch} của {c.sbt_id}")
            expires = c.expires if ttl is None else min(now + ttl, c.expires)
            if scope == "execute_approved" and role == "executor" and c.sbt_id == mission_sbt \
                    and not self.store._in_branch(s, c.sbt_id, c.branch, c.agent, mission_key):
                raise AuthError(f"{c.agent} không thuộc Team của nhiệm vụ {mission_key} (nhánh {c.branch})")
            if scope == "execute_approved":
                if role == "executor" and c.sbt_id != mission_sbt:
                    raise AuthError("Người thực hiện phải thuộc Siêu Bộ Tam sở hữu nhiệm vụ")
                if role == "reviewer" and c.sbt_id == mission_sbt:
                    raise AuthError("Người kiểm chứng phải thuộc Siêu Bộ Tam khác (độc lập)")
                other = "reviewer" if role == "executor" else "executor"
                clash = s.scalar(select(HgGrant.grant_id).join(
                    AgentCredential, AgentCredential.credential_id == HgGrant.credential_id).where(
                    AgentCredential.agent == c.agent, HgGrant.mission_key == mission_key,
                    HgGrant.role == other, HgGrant.revoked.is_(False)))
                if clash:
                    raise AuthError(f"{c.agent} đã giữ vai trò {other} trên nhiệm vụ này (phải tách người)")
            gid = str(uuid.uuid4())
            s.add(HgGrant(grant_id=gid, credential_id=credential_id, scope=scope, hg_ref=hg_ref, ts=now,
                          role=role, mission_key=mission_key, expires=expires, revoked=False))
            self.store._audit(s, "HG_SCOPE_GRANTED", c.sbt_id, c.branch,
                              {"credential_id": credential_id, "scope": scope, "hg_ref": hg_ref, "role": role,
                               "mission_key": mission_key, "expires": expires})
        p = self.principal_by_credential(credential_id)
        return {"credential_id": credential_id, "grant_id": gid, "scopes": sorted(p.scopes), "role": role,
                "mission_key": mission_key, "expires": expires}

    def revoke_grant(self, grant_id: str) -> dict:
        with self.store._tx() as s:
            g = s.get(HgGrant, grant_id)
            if g is None:
                raise AuthError("Không có quyền HG này")
            g.revoked = True
            c = s.get(AgentCredential, g.credential_id)
            self.store._audit(s, "HG_GRANT_REVOKED", c.sbt_id, c.branch, {"grant_id": grant_id})
        return {"grant_id": grant_id, "revoked": True}

    def revoke(self, credential_id: str) -> dict:
        with self.store._tx() as s:
            c = s.get(AgentCredential, credential_id)
            if c is None:
                raise AuthError("Không có credential này")
            c.revoked = True
            self.store._audit(s, "AGENT_TOKEN_REVOKED", c.sbt_id, c.branch, {"credential_id": credential_id})
        return {"credential_id": credential_id, "revoked": True}

    def principal(self, token: str) -> Principal:
        if not token.startswith("cfpa_"):
            raise AuthError("Cần token riêng của tác nhân")
        with self.store._sm() as s:
            c = s.scalar(select(AgentCredential).where(AgentCredential.token_sha256 == _h(token)))
            if c is None or c.revoked or c.expires <= self.store.clock():
                raise AuthError("Token tác nhân không hợp lệ, đã hết hạn hoặc đã thu hồi")
            if not self.store._in_branch(s, c.sbt_id, c.branch, c.agent):        # ADDENDUM-12 điểm 2
                raise AuthError("Token tác nhân không hợp lệ: tác nhân không còn thuộc nhánh này")
            return self._principal(s, c)

    def principal_by_credential(self, credential_id: str) -> Principal:
        with self.store._sm() as s:
            return self._principal(s, s.get(AgentCredential, credential_id))

    def _principal(self, s, c: AgentCredential) -> Principal:
        """Quyền HG chỉ tính từ các lần cấp còn hiệu lực (chưa hết hạn, chưa thu hồi)."""
        now = self.store.clock()
        base = set(json.loads(c.scopes)) - set(HG_SCOPES)
        grants = tuple((g.scope, g.role, g.mission_key, g.expires) for g in s.scalars(
            select(HgGrant).where(HgGrant.credential_id == c.credential_id, HgGrant.revoked.is_(False)))
            if g.expires > now and not (g.scope == "execute_approved" and g.role == "executor"
                                        and not self.store._in_branch(s, c.sbt_id, c.branch, c.agent,
                                                                      g.mission_key)))
        return Principal(c.credential_id, c.agent, c.sbt_id, c.branch,
                         frozenset(base | {g[0] for g in grants}), grants)


def require(p: Principal, scope: str) -> Principal:
    if scope not in p.scopes:
        hint = " (cần phê duyệt Human Governance qua cổng riêng)" if scope in HG_SCOPES else ""
        raise AuthError(f"Thiếu quyền {scope}{hint}")
    return p


__all__ = ["EVIDENCE_LAYERS", "EXEC_ROLES", "TOKEN_ISSUE_MAX", "TTL_OFFLINE_MAX_S", "TTL_EXEC_MAX_S", "AgentAuth", "AuthError", "DEFAULT_SCOPES", "HG_SCOPES", "Principal", "SCOPES", "StoreError", "require"]
