"""Agent tools backed by real Azure services: an Azure Function (HTTP API) and a Logic App (workflow)."""
from typing import Annotated, Literal

import httpx
from agent_framework import tool
from pydantic import Field

from config import ESCALATION_URL, FUNCTIONS_BASE_URL, function_key

TIMEOUT = httpx.Timeout(30.0)  # the first call after idle can be slow (cold start)


def _result(response: httpx.Response) -> dict:
    """Return the JSON body, or a clear error the model can read. Never raise into the agent loop."""
    try:
        body = response.json()
    except ValueError:
        body = {"raw": response.text[:200]}
    return body if response.is_success else {"error": body.get("error", body), "status": response.status_code}


# >>> SOLUTION: GET {FUNCTIONS_BASE_URL}/orders/{order_id} with the header x-functions-key
@tool
def get_order_status(order_id: Annotated[str, Field(description="Order number, 4 digits, e.g. 1001")]) -> dict:
    """Get the status and delivery estimate of an order."""
    response = httpx.get(f"{FUNCTIONS_BASE_URL}/orders/{order_id}",
                         headers={"x-functions-key": function_key()}, timeout=TIMEOUT)
    return _result(response)
# <<< SOLUTION


# >>> SOLUTION: POST {FUNCTIONS_BASE_URL}/tickets with JSON {"summary": ...} and the header x-functions-key
@tool
def create_support_ticket(summary: Annotated[str, Field(description="Short problem description")]) -> dict:
    """Open a support ticket and return its id."""
    response = httpx.post(f"{FUNCTIONS_BASE_URL}/tickets", json={"summary": summary},
                          headers={"x-functions-key": function_key()}, timeout=TIMEOUT)
    return _result(response)
# <<< SOLUTION


# >>> SOLUTION: POST the Logic App trigger URL with JSON {"ticket_id", "priority", "reason"}
@tool
def escalate_ticket(
    ticket_id: Annotated[str, Field(description="Ticket id returned by create_support_ticket, e.g. TCK-1234")],
    priority: Annotated[Literal["low", "medium", "high"], Field(description="Urgency of the problem")],
    reason: Annotated[str, Field(description="Why it needs escalation")],
) -> dict:
    """Send a ticket to the escalation workflow. High priority goes to the on-call team."""
    response = httpx.post(ESCALATION_URL, json={"ticket_id": ticket_id, "priority": priority, "reason": reason},
                          timeout=TIMEOUT)
    return _result(response)
# <<< SOLUTION
