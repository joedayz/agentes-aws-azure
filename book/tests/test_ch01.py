"""Chapter 1 controls: the deterministic paths behave the same every time, and their limits are explicit."""
import sys
from pathlib import Path

from agentlab import ModelResponse
from agentlab.models import ScriptedModel

sys.path.insert(0, str(Path(__file__).parent.parent / "part-1" / "ch01-agente-o-no"))
from approaches import traditional, workflow  # noqa: E402


def classifier(intent: str, order_id: str = ""):
    return ScriptedModel([lambda m: ModelResponse(text=f'{{"intent": "{intent}", "order_id": "{order_id}"}}')])


NEVER = ScriptedModel([lambda m: (_ for _ in ()).throw(AssertionError("answer model must not be called"))])


def test_traditional_is_deterministic_and_free():
    runs = {traditional("Where is order 1002?").answer for _ in range(5)}
    assert runs == {"Order 1002 is processing, estimated delivery: 5 days."}
    assert traditional("Where is order 1002?").model_calls == 0


def test_traditional_validates_order_ids():
    assert "4 digits" in traditional("Where is order 12345?").answer


def test_workflow_code_decides_after_classification():
    run = workflow("where is my order 1001", classifier("order", "1001"), NEVER)
    assert run.answer.startswith("Order 1001 is shipped") and run.model_calls == 1


def test_workflow_asks_for_missing_order_number_instead_of_guessing():
    # The agent in the lab invented order 1001 for this request; the workflow cannot, by construction.
    assert workflow("my order has not arrived", classifier("order"), NEVER).answer == "Please tell me your order number."


def test_workflow_handles_one_intent_only():
    # Documented limit: a mixed request is routed to a single intent. This is why the agent wins on "mixed".
    run = workflow("Where is order 1001, and how many vacation days do I get?", classifier("order", "1001"), NEVER)
    assert "shipped" in run.answer and "30" not in run.answer
