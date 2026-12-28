"""Supervisor pattern: each specialist agent becomes a tool of the supervisor with agent.as_tool()."""
import asyncio

from agent_framework import Agent

from config import make_client, tools_used
from specialists import billing_agent, order_agent, policy_agent


async def main() -> None:
    # >>> SOLUTION: turn each specialist into a tool with as_tool(name=..., description=...) and give them to a supervisor Agent
    supervisor = Agent(
        client=make_client(),
        instructions=(
            "You are a support supervisor. Delegate each part of the request to the right specialist, then combine "
            "their answers into one short reply. Include the order number in every question you send, because "
            "specialists do not see the conversation. Never invent data."
        ),
        tools=[
            order_agent().as_tool(name="shipping_specialist", description="Ask about order shipping and delivery."),
            billing_agent().as_tool(name="billing_specialist", description="Ask about invoices, payments, refunds."),
            policy_agent().as_tool(name="policy_specialist", description="Ask about company policies."),
        ],
    )
    # <<< SOLUTION
    for question in ["Where is order 1002?",
                     "Where is order 1002, was I charged correctly, and how many remote days do I get per week?"]:
        response = await supervisor.run(question)
        print(f"Q: {question}\n   specialists called: {tools_used(response)}\n   A: {response.text}\n")


if __name__ == "__main__":
    asyncio.run(main())
