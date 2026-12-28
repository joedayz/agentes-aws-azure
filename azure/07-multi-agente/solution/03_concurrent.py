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
    # >>> SOLUTION: keep the answers that are not NOT_MINE, build "name: text" lines and ask the summarizer to merge them
    answers = [(r.executor_id, r.agent_response.text.strip()) for r in results]
    for name, text in answers:
        print(f"   {name:<14} {text[:150]}")
    notes = "\n".join(f"{name}: {text}" for name, text in answers if NOT_MINE not in text)
    return (await summarizer.run(notes)).text
    # <<< SOLUTION


async def main() -> None:
    # >>> SOLUTION: ConcurrentBuilder(participants=[...]).with_aggregator(merge).build()
    workflow = ConcurrentBuilder(participants=[order_agent(), billing_agent(), policy_agent()]).with_aggregator(merge).build()
    # <<< SOLUTION
    print("specialist answers:")
    start = time.perf_counter()
    result = await workflow.run("For order 1002: where is it, and was it billed correctly?")
    print(f"final ({time.perf_counter() - start:.1f}s): {result.get_outputs()[-1]}")


if __name__ == "__main__":
    asyncio.run(main())
