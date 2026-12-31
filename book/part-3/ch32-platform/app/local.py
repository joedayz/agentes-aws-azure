"""The platform in-process, with local stores: the client the scenarios use when nothing is deployed."""
from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from agentlab.durable import ApprovalError

from .platform import Faults, LocalCarrier, Platform, SimulatedCrash
from .stores_local import LocalStores


class LocalClient:
    def __init__(self, folder: Path, agent_model, router_model, embed, **platform_kw):
        self.stores = LocalStores.at(folder)
        self.carrier = LocalCarrier()
        self.platform = Platform(self.stores, agent_model, router_model, embed, self.carrier, chaos=True, **platform_kw)

    def chat(self, run_id, user, message, session=None, faults=None) -> dict:
        try:
            return asdict(self.platform.handle(run_id, user, message, session, Faults(**(faults or {}))))
        except SimulatedCrash:
            return {"run_id": run_id, "status": "crashed", "answer": "", "effects": [], "verified": False}

    def decide(self, approval_id, approver, approve) -> dict:
        try:
            return self.platform.decide(approval_id, approver, approve)
        except ApprovalError as exc:
            return {"error": str(exc)}

    def set_carrier_down(self, down: bool) -> None:
        self.carrier.down = down

    def refunds(self, order_id: str) -> list:
        return self.stores.ledger.refunds(order_id)

    def audit(self, session_prefix: str) -> list[dict]:
        return [r for r in self.stores.audit.records() if str(r.get("session", "")).startswith(session_prefix)]

    def approval(self, approval_id: str):
        return self.stores.approvals.get(approval_id)

    def slis(self) -> dict:
        from agentlab.slo import slis
        return slis(self.platform.tel.finished())
