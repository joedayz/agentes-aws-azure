"""Concurrent workflow: the same question goes to all specialists at the same time; an aggregator merges the answers."""
import asyncio
import time

from agent_framework import Agent
from agent_framework.orchestrations import ConcurrentBuilder

from config import make_client
from specialists import NOT_MINE, billing_agent, order_agent, policy_agent

summarizer = Agent(client=make_client(), name="summarizer",
                   instructions="Merge the specialist answers into one short reply. Use only their facts. Do not ask questions.")


async def merge(results) -> str:
    """Custom aggregator: receives one AgentExecutorResponse per participant."""
    # TODO: keep the answers that are not NOT_MINE, build "name: text" lines and ask the summarizer to merge them
    raise NotImplementedError


async def main() -> None:
    # TODO: ConcurrentBuilder(participants=[...]).with_aggregator(merge).build()
    raise NotImplementedError
    print("specialist answers:")
    start = time.perf_counter()
    result = await workflow.run("For order 1002: where is it, and was it billed correctly?")
    print(f"final ({time.perf_counter() - start:.1f}s): {result.get_outputs()[-1]}")


if __name__ == "__main__":
    asyncio.run(main())
