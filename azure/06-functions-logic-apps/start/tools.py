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


# TODO: GET {FUNCTIONS_BASE_URL}/orders/{order_id} with the header x-functions-key
raise NotImplementedError


# TODO: POST {FUNCTIONS_BASE_URL}/tickets with JSON {"summary": ...} and the header x-functions-key
raise NotImplementedError


# TODO: POST the Logic App trigger URL with JSON {"ticket_id", "priority", "reason"}
raise NotImplementedError
