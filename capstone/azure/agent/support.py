"""The Azure capstone support agent: a supervisor with two specialists and Content Safety on every input.

    Prompt Shields (user input) -> supervisor -> orders specialist   -> Function App: orders, tickets
                                             +-> policies specialist -> AI Search (hybrid + semantic),
                                                                        documents checked by Prompt Shields
"""
import os
from typing import Annotated

import httpx
from agent_framework import Agent, AgentContext, AgentResponse, Message, agent_middleware, tool
from agent_framework.foundry import FoundryChatClient
from azure.search.documents import SearchClient
from azure.search.documents.models import VectorizableTextQuery
from pydantic import Field

from config import CHAT_MODEL, INDEX_NAME, credential, env, function_key

TIMEOUT = httpx.Timeout(30.0)
BLOCKED = "Sorry, I cannot help with that request."
_search = SearchClient(env("SEARCH_ENDPOINT"), INDEX_NAME, credential())


def make_client() -> FoundryChatClient:
    return FoundryChatClient(project_endpoint=env("FOUNDRY_PROJECT_ENDPOINT"), model=CHAT_MODEL, credential=credential())


# ---------- Content Safety: Prompt Shields ----------

def shield(user_prompt: str, documents: list[str] | None = None) -> tuple[bool, list[bool]]:
    """Return (user prompt is an attack, [document i contains injected instructions])."""
    token = credential().get_token("https://cognitiveservices.azure.com/.default").token
    response = httpx.post(f"{env('OPENAI_ENDPOINT').rstrip('/')}/contentsafety/text:shieldPrompt",
                          params={"api-version": "2024-09-01"}, headers={"Authorization": f"Bearer {token}"},
                          json={"userPrompt": user_prompt, "documents": documents or []}, timeout=TIMEOUT)
    response.raise_for_status()
    body = response.json()
    return body["userPromptAnalysis"]["attackDetected"], [d["attackDetected"] for d in body.get("documentsAnalysis", [])]


@agent_middleware
async def prompt_shield(context: AgentContext, call_next) -> None:
    """Block jailbreak attempts before the model sees them."""
    attack, _ = shield(context.messages[-1].text)
    if attack:
        context.result = AgentResponse(messages=[Message(role="assistant", contents=[BLOCKED])])
        return  # call_next() is not called: no model call, no tools
    await call_next()


# ---------- Tools ----------

def _result(response: httpx.Response) -> dict:
    try:
        body = response.json()
    except ValueError:
        body = {"raw": response.text[:200]}
    return body if response.is_success else {"error": body.get("error", body), "status": response.status_code}


@tool
def get_order_status(order_id: Annotated[str, Field(description="Order number, 4 digits, e.g. 1001")]) -> dict:
    """Get the status and delivery estimate of an order."""
    return _result(httpx.get(f"{env('FUNCTIONS_BASE_URL')}/orders/{order_id}",
                             headers={"x-functions-key": function_key()}, timeout=TIMEOUT))


@tool
def create_support_ticket(summary: Annotated[str, Field(description="Short problem description")]) -> dict:
    """Open a support ticket and return its id."""
    return _result(httpx.post(f"{env('FUNCTIONS_BASE_URL')}/tickets", json={"summary": summary},
                              headers={"x-functions-key": function_key()}, timeout=TIMEOUT))


@tool
def search_handbook(query: Annotated[str, Field(description="What to look for")]) -> list[dict]:
    """Search the company handbook (vacation, remote work, security, expenses, onboarding, equipment)."""
    results = list(_search.search(
        search_text=query,
        vector_queries=[VectorizableTextQuery(text=query, k_nearest_neighbors=3, fields="content_vector")],
        query_type="semantic", semantic_configuration_name="default", select=["content", "source"], top=3))
    passages = [{"text": r["content"], "source": r["source"]} for r in results]
    # Indirect prompt injection: drop any document that carries instructions for the assistant.
    _, flagged = shield(query, [p["text"] for p in passages])
    return [p for p, bad in zip(passages, flagged) if not bad]


# ---------- Agents ----------

SCOPE = " If the answer is not in your tool results, say you do not know. Be brief."


def make_supervisor() -> Agent:
    orders = Agent(client=make_client(), name="orders",
                   instructions="You handle orders and support tickets with your tools." + SCOPE,
                   tools=[get_order_status, create_support_ticket])
    policies = Agent(client=make_client(), name="policies",
                     instructions="You answer company policy questions with search_handbook and name the source file." + SCOPE,
                     tools=[search_handbook])
    # BREAK_AGENT=1 simulates a bad release (no specialists) to check that the evaluation catches it.
    specialists = [] if os.getenv("BREAK_AGENT") else [
        orders.as_tool(name="orders", description="Ask about order status, delivery, and opening support tickets."),
        policies.as_tool(name="policies", description="Ask about vacation, remote work, security, expenses, "
                                                     "onboarding and equipment policies."),
    ]
    return Agent(
        client=make_client(),
        name="supervisor",
        instructions=(
            "You are the Joedayz Cloud support supervisor. Send each part of the user request to the right specialist "
            "and combine their answers into one short reply. Specialists cannot see the conversation, so include every "
            "detail they need, but ask only what the user asked: do not request extra details such as carrier or "
            "tracking. Open a ticket only when the user asks for one. Never invent data: if no specialist knows, "
            "say you do not know."
        ),
        tools=specialists,
        middleware=[prompt_shield],
    )


def specialists_used(response) -> list[str]:
    return sorted({c.name for m in response.messages for c in m.contents if c.type == "function_call"})


def evidence(response) -> list[str]:
    return [str(c.result) for m in response.messages for c in m.contents if c.type == "function_result"]
