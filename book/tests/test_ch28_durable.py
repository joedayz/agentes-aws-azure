"""Chapter 28 controls: replay, idempotency in the crash window, durable approvals, retries and the saga.

A crash is simulated by making crash_point raise; the lab does the same with a real `kill`-like os._exit.
"""
import json
import threading
import time

import pytest

from agentlab import ModelResponse, ToolCall
from agentlab import durable
from agentlab.domain import DATA, order_context, search_handbook
from agentlab.durable import (ApprovalError, ApprovalStore, Cursor, Journal, Ledger, NonDeterminism, RetryPolicy,
                              TransientError, approved_refund_saga, call_with_retries, ledger_refund_tool, run_durable)
from agentlab.models import ScriptedModel
from agentlab.security import PolicyEngine, Principal
from agentlab.support import RESOLVERS, TOOLS, SupportAgent
from agentlab.tools import ToolRegistry

POLICY = PolicyEngine.from_file(DATA / "policy.json")
SUPERVISOR = Principal("sofia", frozenset({"supervisor"}))
MULTI_STEP = "Check order 1003 and, if it was delivered, refund 15 USD because the box was damaged."


class Crash(Exception):
    pass


@pytest.fixture
def crash_at(monkeypatch):
    """crash_at("after_effect:refund_order") makes the next run die there, once."""
    armed = {"point": None}

    def fake(name):
        if armed["point"] == name:
            armed["point"] = None
            raise Crash(name)
    monkeypatch.setattr(durable, "crash_point", fake)
    return lambda point: armed.__setitem__("point", point)


def refund_flow_model():
    """get_order_status, then refund_order, then answer with what the refund returned."""
    def rule(messages):
        steps = sum(1 for m in messages if m.role == "assistant")
        if steps == 0:
            return ModelResponse(tool_calls=[ToolCall("a", "get_order_status", {"order_id": "1003"})])
        if steps == 1:
            return ModelResponse(tool_calls=[ToolCall("b", "refund_order",
                                                      {"order_id": "1003", "amount": 15, "reason": "damaged box"})])
        return ModelResponse(text="Done: " + messages[-1].content)
    return ScriptedModel([rule])


def make(tmp_path, model, use_keys=True, approvals=None):
    ledger = Ledger(tmp_path / "ledger.db")
    tools = [ledger_refund_tool(ledger, use_keys) if t.name == "refund_order" else
             (search_handbook if t.name == "search_handbook" else t) for t in TOOLS]
    agent = SupportAgent(model, tmp_path / "audit.jsonl", tools=tools, approvals=approvals)
    return agent, ledger, Journal(tmp_path / "journal.db")


# ---------- replay ----------

def test_a_completed_run_is_not_executed_again(tmp_path):
    model = refund_flow_model()
    agent, ledger, journal = make(tmp_path, model)
    first = run_durable(agent, journal, "r1", "ana", MULTI_STEP)
    assert first.status == "completed" and first.executed == 5 and model.calls == 3
    again = run_durable(agent, journal, "r1")
    assert again.answer == first.answer and model.calls == 3 and len(ledger.refunds()) == 1


def test_resume_after_a_crash_in_the_window_refunds_once(tmp_path, crash_at):
    model = refund_flow_model()
    agent, ledger, journal = make(tmp_path, model)
    crash_at("after_effect:refund_order")             # refund written, step not recorded
    with pytest.raises(Crash):
        run_durable(agent, journal, "r1", "ana", MULTI_STEP)
    assert len(ledger.refunds()) == 1 and journal.unfinished() == ["r1"]
    resumed = run_durable(agent, journal, "r1")
    assert resumed.status == "completed"
    assert resumed.replayed == 3                        # model, get_order_status, model
    assert len(ledger.refunds()) == 1                   # the key "<run>/<step>" deduplicated the second write
    assert "deduplicated" in resumed.answer
    assert model.calls == 3                             # two model calls replayed, one live after the crash


def test_without_idempotency_keys_the_same_crash_refunds_twice(tmp_path, crash_at):
    agent, ledger, journal = make(tmp_path, refund_flow_model(), use_keys=False)
    crash_at("after_effect:refund_order")
    with pytest.raises(Crash):
        run_durable(agent, journal, "r1", "ana", MULTI_STEP)
    run_durable(agent, journal, "r1")
    assert len(ledger.refunds()) == 2


def test_a_crash_after_the_record_needs_no_deduplication(tmp_path, crash_at):
    agent, ledger, journal = make(tmp_path, refund_flow_model())
    crash_at("before_record:get_order_status")
    with pytest.raises(Crash):
        run_durable(agent, journal, "r1", "ana", MULTI_STEP)
    assert run_durable(agent, journal, "r1").status == "completed" and len(ledger.refunds()) == 1


def test_changed_code_is_detected_instead_of_replayed(tmp_path):
    journal = Journal(tmp_path / "j.db")
    journal.begin("r", "ana", "x")
    Cursor(journal, "r").step("tool", ["get_order_status", {"order_id": "1001"}], lambda: {"ok": True})
    with pytest.raises(NonDeterminism):
        Cursor(journal, "r").step("tool", ["get_order_status", {"order_id": "1002"}], lambda: {"ok": True})


def test_each_step_gets_its_own_idempotency_key(tmp_path):
    journal = Journal(tmp_path / "j.db")
    journal.begin("r", "ana", "x")
    c = Cursor(journal, "r")
    keys = [c.step("tool", i, durable.current_idempotency_key) for i in range(2)]
    assert keys == ["r/0", "r/1"] and durable.current_idempotency_key() is None


# ---------- durable approvals ----------

def large_refund_model():
    def rule(messages):
        if not any(m.role == "tool" for m in messages):
            return ModelResponse(tool_calls=[ToolCall("a", "refund_order",
                                                      {"order_id": "1003", "amount": 500, "reason": "late"})])
        return ModelResponse(text="Your refund is waiting for a supervisor.")
    return ScriptedModel([rule])


@pytest.fixture
def pending(tmp_path):
    clock = {"now": 1000.0}
    store = ApprovalStore(tmp_path / "approvals.db", ttl_seconds=3600, clock=lambda: clock["now"])
    agent, ledger, journal = make(tmp_path, large_refund_model(), approvals=store)
    out = run_durable(agent, journal, "r1", "ana", "Order 1003 was late. Refund 500 USD please.")
    assert out.status == "waiting_approval" and not ledger.refunds()
    (approval,) = store.list("pending")
    return store, agent, ledger, journal, approval, clock


def test_approval_survives_a_restart_and_is_frozen(pending, tmp_path):
    store, _, _, _, approval, _ = pending
    reopened = ApprovalStore(tmp_path / "approvals.db")
    a = reopened.get(approval["id"])
    assert a["arguments"] == {"order_id": "1003", "amount": 500, "reason": "late"} and a["principal"] == "ana"


def test_a_replayed_step_does_not_queue_a_second_approval(pending, crash_at, tmp_path):
    store, agent, _, journal, _, _ = pending
    crash_at("before_record:refund_order")
    with pytest.raises(Crash):
        run_durable(agent, journal, "r2", "ana", "Order 1003 was late. Refund 500 USD please.")
    run_durable(agent, journal, "r2")
    assert len(store.list("pending")) == 2           # one for r1, one for r2: the retried step reused its id


@pytest.mark.parametrize("approver, message", [
    (Principal("ana", frozenset({"supervisor"})), "own request"),
    (Principal("luis", frozenset({"customer"})), "no approver role"),
])
def test_separation_of_duties(pending, approver, message):
    store, *_, approval, _ = pending
    with pytest.raises(ApprovalError, match=message):
        store.decide(approval["id"], approver, True)


def test_an_expired_approval_cannot_be_approved(pending):
    store, *_, approval, clock = pending
    clock["now"] += 3601
    with pytest.raises(ApprovalError, match="expired"):
        store.decide(approval["id"], SUPERVISOR, True)
    assert store.get(approval["id"])["status"] == "expired"


def test_approved_call_runs_once_and_rejected_never_runs(pending):
    store, agent, ledger, *_ = pending
    approval = pending[4]
    store.decide(approval["id"], SUPERVISOR, True)
    with pytest.raises(ApprovalError, match="already approved"):
        store.decide(approval["id"], SUPERVISOR, False)
    first = store.execute(approval["id"], agent.gateway.tools, POLICY, RESOLVERS)
    second = store.execute(approval["id"], agent.gateway.tools, POLICY, RESOLVERS)
    assert first == second and first["result"]["amount"] == 500 and len(ledger.refunds()) == 1


def test_rejected_approval_never_executes(pending):
    store, agent, ledger, *_ = pending
    approval = pending[4]
    store.decide(approval["id"], SUPERVISOR, False)
    with pytest.raises(ApprovalError, match="rejected"):
        store.execute(approval["id"], agent.gateway.tools, POLICY, RESOLVERS)
    assert not ledger.refunds()


def test_policy_is_checked_again_at_execution(pending):
    store, agent, ledger, *_ = pending
    approval = pending[4]
    store.decide(approval["id"], SUPERVISOR, True)
    changed = {"refund_order": lambda args: {**order_context(args), "owner": "luis"}}   # ownership moved meanwhile
    result = store.execute(approval["id"], agent.gateway.tools, POLICY, changed)
    assert result["ok"] is False and "denied at execution" in result["error"] and not ledger.refunds()


def test_tampered_arguments_are_refused(pending):
    store, agent, ledger, *_ = pending
    approval = pending[4]
    store.decide(approval["id"], SUPERVISOR, True)
    store.conn.execute("UPDATE approvals SET arguments = ? WHERE id = ?",
                       (json.dumps({"order_id": "1003", "amount": 5000, "reason": "late"}), approval["id"]))
    with pytest.raises(ApprovalError, match="changed"):
        store.execute(approval["id"], agent.gateway.tools, POLICY, RESOLVERS)


# ---------- retries, timeouts and the saga ----------

class Accounting:
    """A fake external accounting API: fails `failures` times, or hangs once, then works."""

    def __init__(self, ledger, failures=0, hang_first=0.0, permanent=False):
        self.ledger, self.failures, self.hang_first, self.permanent = ledger, failures, hang_first, permanent
        self.calls = 0
        self._lock = threading.Lock()

    def __call__(self, refund_id, amount, key):
        with self._lock:
            self.calls += 1
            n = self.calls
        if self.permanent:
            raise TransientError("503 service unavailable")
        if n <= self.failures:
            raise TransientError(f"503 on call {n}")
        if n == 1 and self.hang_first:
            time.sleep(self.hang_first)              # the first call is slow; it still completes later
        return self.ledger.credit_note(refund_id, amount, key)


FAST = RetryPolicy(attempts=4, base_delay=0.01, timeout=0.2)


def test_backoff_doubles_and_permanent_errors_are_not_retried():
    assert RetryPolicy(attempts=4, base_delay=0.1).delays() == [0.1, 0.2, 0.4]
    calls = []
    report = call_with_retries(lambda: calls.append(1) or (_ for _ in ()).throw(ValueError("bad request")), FAST)
    assert not report.ok and report.attempts == 1 and len(calls) == 1


@pytest.mark.parametrize("accounting_kwargs, status, attempts", [
    ({}, "completed", 1),
    ({"failures": 2}, "completed", 3),
    ({"permanent": True}, "compensated", 4),
])
def test_saga(pending, tmp_path, accounting_kwargs, status, attempts):
    store, agent, ledger, journal, approval, _ = pending
    store.decide(approval["id"], SUPERVISOR, True)
    accounting = Accounting(ledger, **accounting_kwargs)
    result = approved_refund_saga(approval["id"], store, agent.gateway.tools, POLICY, RESOLVERS, ledger, accounting,
                                  journal, FAST)
    assert (result.status, result.attempts) == (status, attempts)
    refunds = ledger.refunds()
    assert len(refunds) == 1
    assert refunds[0][3] == ("voided" if status == "compensated" else "done")
    assert len(ledger.credit_notes()) == (0 if status == "compensated" else 1)


def test_a_timeout_retries_and_the_late_call_does_not_duplicate(pending):
    store, agent, ledger, journal, approval, _ = pending
    store.decide(approval["id"], SUPERVISOR, True)
    accounting = Accounting(ledger, hang_first=0.4)
    result = approved_refund_saga(approval["id"], store, agent.gateway.tools, POLICY, RESOLVERS, ledger, accounting,
                                  journal, FAST)
    assert result.status == "completed" and result.attempts == 2 and "timeout" in result.errors[0]
    time.sleep(0.5)                                  # let the slow first call finish
    assert accounting.calls == 2 and len(ledger.credit_notes()) == 1


def test_a_crash_between_saga_steps_resumes_without_refunding_twice(pending, crash_at):
    store, agent, ledger, journal, approval, _ = pending
    store.decide(approval["id"], SUPERVISOR, True)
    crash_at("before_record:saga_refund")
    with pytest.raises(Crash):
        approved_refund_saga(approval["id"], store, agent.gateway.tools, POLICY, RESOLVERS, ledger,
                             Accounting(ledger), journal, FAST)
    result = approved_refund_saga(approval["id"], store, agent.gateway.tools, POLICY, RESOLVERS, ledger,
                                  Accounting(ledger), journal, FAST)
    assert result.status == "completed" and len(ledger.refunds()) == 1 and len(ledger.credit_notes()) == 1
