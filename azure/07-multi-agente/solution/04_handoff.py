"""Handoff workflow: a front desk agent hands the conversation to the specialist that fits."""
import asyncio

from agent_framework import Agent
from agent_framework.orchestrations import HandoffBuilder

from config import make_client
from specialists import billing_agent, order_agent, policy_agent


# In this pattern a specialist passes the conversation on instead of saying "not my area".
HANDOFF_RULE = (" Answer your part first. If another part of the request belongs to another specialist, "
                "hand off to that specialist. Be brief.")


def build_workflow():
    """Workflows keep state between runs, so build a new one for each conversation."""
    front_desk = Agent(client=make_client(), name="front_desk", description="First contact with the customer.",
                       instructions="Hand off to the specialist that fits the request. Do not answer yourself.",
                       require_per_service_call_history_persistence=True)
    orders, billing, policies = order_agent(HANDOFF_RULE), billing_agent(HANDOFF_RULE), policy_agent(HANDOFF_RULE)

    # >>> SOLUTION: HandoffBuilder with the four participants and front_desk as start agent; front_desk hands off to every specialist and each specialist to the other two
    specialists = [orders, billing, policies]
    builder = HandoffBuilder(participants=[front_desk, *specialists]).with_start_agent(front_desk)
    builder.add_handoff(front_desk, specialists)
    for agent in specialists:
        builder.add_handoff(agent, [other for other in specialists if other is not agent])
    # <<< SOLUTION
    return builder.build()


async def main() -> None:
    for question in ["I was charged twice for order 1002, can you check the invoice?",
                     "How many vacation days do I get per year?"]:
        print(f"Q: {question}")
        result = await build_workflow().run(question)
        for event in result:
            if event.type == "handoff_sent":
                print(f"   handoff  {event.data.source} -> {event.data.target}")
            elif event.type == "output" and getattr(event.data, "text", ""):
                print(f"   answer   {event.data.text[:200]}")
        # Without autonomous mode the workflow stops and waits for the next user message.
        print(f"   waiting for the user: {bool(result.get_request_info_events())}\n")


if __name__ == "__main__":
    asyncio.run(main())
