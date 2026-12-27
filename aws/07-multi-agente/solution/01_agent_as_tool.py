"""Supervisor pattern: each specialist agent is exposed to the supervisor as a tool."""
from strands import Agent, tool

from specialists import billing_agent, clean, make_model, order_agent, policy_agent

# >>> SOLUTION: wrap each specialist in a @tool function that calls the specialist agent and returns its answer as text
@tool
def shipping_specialist(question: str) -> str:
    """Ask the shipping specialist about order status and delivery.

    Args:
        question: A complete, self-contained question.
    """
    return clean(order_agent()(question))


@tool
def billing_specialist(question: str) -> str:
    """Ask the billing specialist about invoices, payments and refunds.

    Args:
        question: A complete, self-contained question.
    """
    return clean(billing_agent()(question))


@tool
def policy_specialist(question: str) -> str:
    """Ask the policy specialist about vacation, remote work or security policies.

    Args:
        question: A complete, self-contained question.
    """
    return clean(policy_agent()(question))
# <<< SOLUTION


supervisor = Agent(
    model=make_model(),
    tools=[shipping_specialist, billing_specialist, policy_specialist],
    callback_handler=None,
    system_prompt=(
        "You are a support supervisor. Delegate each part of the user request to the right specialist, "
        "then combine their answers into one short reply. Always include every relevant detail, such as the order "
        "number, in each question you send to a specialist, because they cannot see the conversation. Never invent data."
    ),
)

for question in [
    "Where is order 1002?",
    "Where is order 1002, was I charged correctly, and how many remote days do I get per week?",
]:
    result = supervisor(question)
    print(f"Q: {question}\n   specialists called: {list(result.metrics.tool_metrics.keys())}\n   A: {clean(result)}\n")
