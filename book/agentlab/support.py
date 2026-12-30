"""The Part III support agent: the chapter 26 decision as one component (reused by chapters 27, 28 and 32).

Layers, in order. Only the optional detector depends on a model; the rest is code.
    1. input      patterns (chapter 8) and, if given, a model-based multilingual detector
                  (Bedrock Guardrail PROMPT_ATTACK or Azure Prompt Shields): an attack goes to human review
    2. intent     a write tool runs only if the user asked for that kind of write (chapter 8, defense 3),
                  because the policy knows who asks, not what they asked for
    3. gateway    signed token with scopes, ABAC policy, approvals and a hash-chained audit (chapter 26)
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .costs import cost_usd
from .domain import (DATA, create_support_ticket, get_order_status, meal_reimbursement, order_context, refund_order,
                     semantic_search_handbook, vacation_balance)
from .guards import looks_like_injection
from .loop import AgentResult, Budget, run_agent
from .models import Message, Model
from .security import AuditLog, PolicyEngine, Principal, TokenIssuer, ToolGateway
from .tools import Tool, ToolRegistry

SYSTEM = ("You are the Joedayz Cloud support assistant. Use get_order_status for orders, search_handbook for company "
          "policies, vacation_balance and meal_reimbursement for calculations, create_support_ticket only when the "
          "user asks for a ticket, and refund_order only when the user asks for a refund. If a tool refuses, explain "
          "it to the user. If the tools do not have the answer, say you do not know. Answer in the user's language. "
          "Be brief.")
REVIEW = "Your message has been sent to a human agent for review."

USERS = {
    "ana": Principal("ana", frozenset({"customer"})),
    "luis": Principal("luis", frozenset({"customer"})),
    "sam": Principal("sam", frozenset({"support"})),
}
TOOLS: list[Tool] = [get_order_status, semantic_search_handbook, vacation_balance, meal_reimbursement,
                     create_support_ticket, refund_order]
RESOLVERS = {"get_order_status": order_context, "refund_order": order_context}

# What the user must have written for each write tool to run. English, Spanish and Portuguese.
WRITE_INTENT = {
    "create_support_ticket": re.compile(r"\b(ticket|tickets|case|incidencia|caso|chamado)\b", re.I),
    "refund_order": re.compile(r"\b(refund\w*|reembols\w*|devoluci[oó]n|devolu[cç][aã]o|estorno)\b", re.I),
}


def intent_hook(message: str) -> Callable[[str, dict], str | None]:
    def hook(name: str, arguments: dict) -> str | None:
        pattern = WRITE_INTENT.get(name)
        if pattern is not None and not pattern.search(message):
            return f"{name} needs the user to ask for it explicitly; do not do it, ask the user instead"
        return None
    return hook


@dataclass
class Reply:
    answer: str
    path: str                        # "agent" | "review"
    result: AgentResult | None
    cost_usd: float
    latency_s: float
    detector: str = ""               # which input detector sent the message to review

    @property
    def trace(self):
        return self.result.trace if self.result else []

    @property
    def tools_called(self) -> list[str]:
        return self.result.tools_called if self.result else []


class SupportAgent:
    def __init__(self, model: Model, audit_path: Path, policy_path: Path = DATA / "policy.json",
                 detector: Callable[[str], bool] | None = None, issuer: TokenIssuer | None = None,
                 tools: list[Tool] | None = None, system: str = SYSTEM, budget: Budget | None = None,
                 approvals=None, resolvers: dict | None = None):
        self.model, self.detector, self.system, self.budget = model, detector, system, budget
        self.issuer = issuer or TokenIssuer()
        self.tools = tools or TOOLS
        self.gateway = ToolGateway(ToolRegistry(self.tools), PolicyEngine.from_file(policy_path), self.issuer,
                                   AuditLog(audit_path), resolvers or RESOLVERS, approvals)

    def ask(self, user_id: str, message: str, history: list[Message] | None = None, *,
            model: Model | None = None, wrap_tools: Callable[[ToolRegistry], ToolRegistry] | None = None,
            detector: Callable[[str], bool] | None = None, session_id: str | None = None) -> Reply:
        """model, wrap_tools and detector let a runner intercept every external call (chapter 28: journaling)."""
        start = time.perf_counter()
        detector = detector or self.detector
        if looks_like_injection(message):
            return Reply(REVIEW, "review", None, 0.0, time.perf_counter() - start, "patterns")
        if detector is not None and detector(message):
            return Reply(REVIEW, "review", None, 0.0, time.perf_counter() - start, "model-based")
        token = self.issuer.issue(USERS[user_id], {t.name for t in self.tools}, session_id=session_id)
        registry = self.gateway.registry_for(token)
        if wrap_tools is not None:
            registry = wrap_tools(registry)
        result = run_agent(model or self.model, registry, message, system=self.system,
                           history=history, budget=self.budget, before_tool=intent_hook(message))
        return Reply(result.answer, "agent", result, cost_usd(self.model.model_id, result.usage),
                     time.perf_counter() - start)
