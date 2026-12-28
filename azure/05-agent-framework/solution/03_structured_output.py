"""Structured output: ask for a typed object instead of free text."""
import asyncio

from agent_framework import Agent
from pydantic import BaseModel, Field

from config import make_client


class TicketTriage(BaseModel):
    category: str = Field(description="One of: billing, shipping, technical, other")
    priority: str = Field(description="One of: low, medium, high")
    summary: str = Field(description="One sentence summary")


async def main() -> None:
    agent = Agent(client=make_client(), instructions="Triage the customer message.")
    # >>> SOLUTION: run the agent with options={"response_format": TicketTriage} and read response.value
    response = await agent.run(
        "I was charged twice for order 1002 and I need this fixed today!",
        options={"response_format": TicketTriage},
    )
    triage = response.value
    # <<< SOLUTION
    print(type(triage).__name__, triage.model_dump())


if __name__ == "__main__":
    asyncio.run(main())
