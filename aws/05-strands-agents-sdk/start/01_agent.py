"""The lesson 04 agent in about 15 lines. Strands runs the loop and keeps the memory."""
from strands import Agent
from strands.models import BedrockModel

from config import MODEL_ID, REGION
from tools import create_support_ticket, get_order_status, search_policies

SYSTEM_PROMPT = (
    "You are a support assistant for Joedayz Cloud. Use get_order_status for order questions, "
    "create_support_ticket when the user asks to open a ticket, and search_policies for company "
    "policies. If the answer is not in a tool result, say you do not know. Answer briefly."
)

# TODO: build the Agent with a BedrockModel, the three tools, the system prompt and callback_handler=None (no streaming to stdout)
raise NotImplementedError

QUESTIONS = [
    "What is the status of order 1001?",
    "How many vacation days do I have per year?",
    "Open a ticket: my invoice is wrong.",
    "And what was the first order I asked about, and is it still on its way?",
]

for question in QUESTIONS:
    result = agent(question)  # the same agent object keeps the conversation
    tools_used = list(result.metrics.tool_metrics.keys())
    print(f"Q: {question}\n   tools so far: {tools_used}\n   A: {str(result).strip()}\n")

print("tokens:", result.metrics.accumulated_usage)
