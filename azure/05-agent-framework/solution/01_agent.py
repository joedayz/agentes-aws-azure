"""An agent with tools and a session. Agent Framework runs the tool loop; the session keeps the history."""
import asyncio

from agent_framework import Agent

from config import is_text_delta, make_client, tools_used
from tools import create_support_ticket, get_order_status, lookup_policy

INSTRUCTIONS = (
    "You are a support assistant for Joedayz Cloud. Use get_order_status for orders, create_support_ticket "
    "to open tickets and lookup_policy for company policies. If a tool does not have the answer, say you do not know. "
    "Be brief."
)
QUESTIONS = [
    "What is the status of order 1001?",
    "How many vacation days do I have per year?",
    "Open a ticket: my invoice is wrong.",
    "And what was the first order I asked about?",
]


async def main() -> None:
    # >>> SOLUTION: build an Agent with make_client(), the instructions and the three tools, then create a session with agent.create_session()
    agent = Agent(
        client=make_client(),
        name="support-agent",
        instructions=INSTRUCTIONS,
        tools=[get_order_status, create_support_ticket, lookup_policy],
    )
    session = agent.create_session()
    # <<< SOLUTION

    for question in QUESTIONS:
        # >>> SOLUTION: await agent.run(question, session=session)
        response = await agent.run(question, session=session)
        # <<< SOLUTION
        print(f"Q: {question}\n   tools: {tools_used(response)}\n   A: {response.text}\n")

    print("--- streaming ---")
    stream = agent.run("Summarize our conversation in one sentence.", session=session, stream=True)
    async for update in stream:
        if is_text_delta(update):
            print(update.text, end="", flush=True)
    final = await stream.get_final_response()  # the complete AgentResponse, same as a non-streamed run
    print(f"\n({len(final.text)} characters)")


if __name__ == "__main__":
    asyncio.run(main())
