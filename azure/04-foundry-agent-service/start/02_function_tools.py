"""Function tools: the agent asks, your code runs the function, and the result goes back."""
import json

from azure.ai.projects.models import FunctionTool, PromptAgentDefinition

from config import MODEL, get_project, tool_calls

AGENT = "course-function-agent"
ORDERS = {"1001": {"status": "shipped", "eta": "2 days"}, "1002": {"status": "processing", "eta": "5 days"}}


def get_order_status(order_id: str) -> dict:
    return ORDERS.get(order_id, {"error": f"order {order_id} not found"})


def create_support_ticket(summary: str) -> dict:
    return {"ticket_id": f"TCK-{sum(map(ord, summary)) % 10000:04d}", "summary": summary}


FUNCTIONS = {"get_order_status": get_order_status, "create_support_ticket": create_support_ticket}

project = get_project()

# TODO: define two FunctionTool objects (name, description, parameters as JSON schema) and register them in the agent definition
raise NotImplementedError

try:
    openai = project.get_openai_client(agent_name=AGENT)
    conversation = openai.conversations.create()

    for question in ["Where is order 1002?", "Open a ticket: my invoice is wrong.", "And is order 1001 on its way too?"]:
        response = openai.responses.create(conversation=conversation.id, input=question)
        used = []
        while True:  # the agent may ask for several functions, one after another
            calls = [item for item in response.output if item.type == "function_call"]
            if not calls:
                break
            outputs = []
            # TODO: run each function_call with its JSON arguments and answer with a function_call_output item that has the same call_id
            raise NotImplementedError
        print(f"Q: {question}\n   functions: {used}\n   A: {response.output_text}\n")

    openai.conversations.delete(conversation.id)
finally:
    project.agents.delete_version(agent_name=AGENT, agent_version=agent.version)
