"""Code interpreter: the agent writes and runs Python in a sandbox to compute exact answers."""
from azure.ai.projects.models import AutoCodeInterpreterToolParam, CodeInterpreterTool, PromptAgentDefinition

from config import MODEL, get_project, tool_calls

AGENT = "course-code-agent"
CSV = "month,orders,revenue\nJan,120,5400\nFeb,98,4900\nMar,143,6150\nApr,160,7520\nMay,151,6040\n"
project = get_project()
openai = project.get_openai_client()

# >>> SOLUTION: upload the CSV with openai.files.create(purpose="assistants") and give its id to CodeInterpreterTool(container=AutoCodeInterpreterToolParam(file_ids=[...]))
uploaded = openai.files.create(purpose="assistants", file=("sales.csv", CSV.encode()))
tool = CodeInterpreterTool(container=AutoCodeInterpreterToolParam(file_ids=[uploaded.id]))
# <<< SOLUTION
agent = project.agents.create_version(
    agent_name=AGENT,
    definition=PromptAgentDefinition(
        model=MODEL,
        instructions="You are a data analyst. Use Python on the uploaded file for every number. Be brief.",
        tools=[tool],
    ),
)

try:
    conversation = openai.conversations.create()
    response = openai.responses.create(
        conversation=conversation.id,
        input="Using sales.csv: which month had the highest revenue per order, and what is the total revenue?",
        extra_body={"agent_reference": {"name": AGENT, "type": "agent_reference"}},
    )
    print("tools:", tool_calls(response))
    for item in response.output:
        if item.type == "code_interpreter_call":
            print("code the agent wrote:\n" + "\n".join("   " + line for line in (item.code or "").splitlines()))
    print("\nanswer:", response.output_text)
        # Expected values, computed locally, to check the agent did not guess.
    rows = [line.split(",") for line in CSV.strip().splitlines()[1:]]
    best = max(rows, key=lambda r: int(r[2]) / int(r[1]))
    print(f"check : best month {best[0]} ({int(best[2]) / int(best[1]):.2f} per order), "
          f"total revenue {sum(int(r[2]) for r in rows)}")
    openai.conversations.delete(conversation.id)
finally:
    project.agents.delete_version(agent_name=AGENT, agent_version=agent.version)
    openai.files.delete(uploaded.id)
