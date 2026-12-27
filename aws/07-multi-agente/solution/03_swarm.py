"""Swarm pattern: agents hand the conversation to each other. There is no fixed order."""
from strands.multiagent import Swarm

from specialists import billing_agent, clean, make_model, order_agent, policy_agent
from strands import Agent

front_desk = Agent(
    name="front_desk", description="First contact. Hands the request to the right specialist.",
    model=make_model(), callback_handler=None,
    system_prompt="You greet the user and hand off to the specialist that fits: order_agent, billing_agent or policy_agent.",
)

# >>> SOLUTION: create a Swarm with the four agents, entry_point=front_desk and max_handoffs=6
swarm = Swarm([front_desk, order_agent(), billing_agent(), policy_agent()], entry_point=front_desk, max_handoffs=6)
# <<< SOLUTION

result = swarm("I was charged twice for order 1002, can you check the invoice?")
print("status:", result.status)
print("agents involved:", [node.node_id for node in result.node_history])
print("final answer:", clean(result.results[result.node_history[-1].node_id].result))
