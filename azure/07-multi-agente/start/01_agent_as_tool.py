"""Supervisor pattern: each specialist agent becomes a tool of the supervisor with agent.as_tool()."""
import asyncio

from agent_framework import Agent

from config import make_client, tools_used
from specialists import billing_agent, order_agent, policy_agent


async def main() -> None:
    # TODO: turn each specialist into a tool with as_tool(name=..., description=...) and give them to a supervisor Agent
    raise NotImplementedError
    for question in ["Where is order 1002?",
                     "Where is order 1002, was I charged correctly, and how many remote days do I get per week?"]:
        response = await supervisor.run(question)
        print(f"Q: {question}\n   specialists called: {tools_used(response)}\n   A: {response.text}\n")


if __name__ == "__main__":
    asyncio.run(main())
