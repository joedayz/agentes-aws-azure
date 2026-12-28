"""The support agent uses an Azure Function and a Logic App as tools."""
import asyncio

from agent_framework import Agent

from config import make_client, tools_used
from tools import create_support_ticket, escalate_ticket, get_order_status

INSTRUCTIONS = (
    "You are a support assistant for Joedayz Cloud. Use get_order_status for orders. "
    "When a customer reports a problem, open a ticket with create_support_ticket. "
    "Escalate with escalate_ticket: priority high for money problems such as double charges, low otherwise. "
    "If a tool returns an error, explain it briefly. Be brief."
)


async def main() -> None:
    # >>> SOLUTION: create the Agent with the three tools and a session, then run the questions in the same session
    agent = Agent(client=make_client(), instructions=INSTRUCTIONS,
                  tools=[get_order_status, create_support_ticket, escalate_ticket])
    session = agent.create_session()
    # <<< SOLUTION
    for question in [
        "Where is order 1002?",
        "I was charged twice for order 1002. Please fix it.",
        "Where is order 12?",
    ]:
        response = await agent.run(question, session=session)
        print(f"Q: {question}\n   tools: {tools_used(response)}\n   A: {response.text}\n")


if __name__ == "__main__":
    asyncio.run(main())
