"""Graph pattern: a fixed workflow triage -> responder -> reviewer."""
from strands import Agent
from strands.multiagent import GraphBuilder

from specialists import clean, lookup_invoice, lookup_order, lookup_policy, make_model


def agent(name: str, prompt: str, tools=None) -> Agent:
    return Agent(name=name, model=make_model(), tools=tools or [], callback_handler=None, system_prompt=prompt)


triage = agent("triage", "Classify the user message as shipping, billing or policy and restate it in one sentence. Be brief.")
responder = agent(
    "responder",
    "Answer the request using your tools: lookup_order, lookup_invoice, lookup_policy. Be brief. Do not show reasoning.",
    tools=[lookup_order, lookup_invoice, lookup_policy],
)
reviewer = agent("reviewer", "Rewrite the answer in a friendly tone in at most two sentences. Keep every fact unchanged.")

# >>> SOLUTION: build a GraphBuilder with the three nodes, edges triage->responder->reviewer and entry point triage
builder = GraphBuilder()
builder.add_node(triage, "triage")
builder.add_node(responder, "responder")
builder.add_node(reviewer, "reviewer")
builder.add_edge("triage", "responder")
builder.add_edge("responder", "reviewer")
builder.set_entry_point("triage")
builder.set_max_node_executions(6)  # safety limits: a graph without them can loop and cost money
builder.set_execution_timeout(120)
graph = builder.build()
# <<< SOLUTION

result = graph("My order 1002 was charged twice. What is going on?")
print("status:", result.status)
print("execution order:", [node.node_id for node in result.execution_order])
print("final answer:", clean(result.results["reviewer"].result))
