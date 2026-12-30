"""Chapter 5 controls: the tool contract holds whatever arguments the model sends."""
import pytest

from agentlab import tool
from agentlab.domain import get_order_status, meal_reimbursement, vacation_balance
from agentlab.tools import IdempotencyStore, idempotent


@pytest.mark.parametrize("used, carried, next_year", [(12, 0, 40), (25, 0, 35), (15, 10, 40), (30, 0, 30), (0, 0, 40)])
def test_vacation_balance(used, carried, next_year):
    assert vacation_balance.invoke({"used_days": used, "carried_in": carried})["result"]["next_year"] == next_year


@pytest.mark.parametrize("costs, total", [([35, 52, 38], 113), ([45, 41, 60, 20], 140), ([12.5, 39.9], 52.4)])
def test_meal_reimbursement(costs, total):
    assert meal_reimbursement.invoke({"daily_costs": costs})["result"]["total"] == total


@pytest.mark.parametrize("args", [{"used_days": 31}, {"used_days": -1}, {"used_days": 5, "carried_in": 11},
                                  {"used_days": "many"}])
def test_vacation_balance_rejects_impossible_inputs(args):
    assert vacation_balance.invoke(args)["ok"] is False


def test_list_arguments_are_typed_in_the_schema():
    prop = meal_reimbursement.schema["parameters"]["properties"]["daily_costs"]
    assert prop["type"] == "array" and prop["items"]["type"] == "number"
    assert meal_reimbursement.invoke({"daily_costs": ["a lot"]})["ok"] is False


@pytest.mark.parametrize("order_id", ["1002 OR 1=1", "../../etc/passwd", "-1", "10021", "", "１００２"])
def test_untrusted_order_ids_never_reach_the_data(order_id):
    result = get_order_status.invoke({"order_id": order_id})
    assert result == {"ok": False, "error": "order_id must be 4 digits"}


def test_idempotency_prevents_a_duplicate_write_on_retry():
    created = []

    @tool(side_effect="write")
    def create_ticket(summary: str) -> dict:
        """Create a ticket."""
        created.append(summary)
        return {"ticket_id": f"TCK-{len(created):04d}"}

    store = IdempotencyStore()
    safe = idempotent(create_ticket, store)
    first = safe.invoke({"summary": "VPN down"})
    retry = safe.invoke({"summary": "VPN down"})
    other = safe.invoke({"summary": "Printer jam"})
    assert first == retry and created == ["VPN down", "Printer jam"] and store.duplicates == 1
    assert other["result"]["ticket_id"] == "TCK-0002" and "idempotent" in safe.tags


def test_write_tools_declare_their_side_effect():
    from agentlab.domain import create_support_ticket

    assert create_support_ticket.side_effect == "write" and get_order_status.side_effect == "none"
