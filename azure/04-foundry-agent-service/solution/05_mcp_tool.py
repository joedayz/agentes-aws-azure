"""Connect the agent to a remote MCP server. Here: the public Microsoft Learn documentation server."""
from azure.ai.projects.models import MCPTool, PromptAgentDefinition

from config import MODEL, get_project, tool_calls

AGENT = "course-mcp-agent"
project = get_project()

# >>> SOLUTION: create an MCPTool for https://learn.microsoft.com/api/mcp with require_approval="never" (read-only documentation)
mcp_tool = MCPTool(
    server_label="mslearn",
    server_url="https://learn.microsoft.com/api/mcp",
    require_approval="never",  # only for read-only servers; use "always" for tools that change data
)
# <<< SOLUTION
agent = project.agents.create_version(
    agent_name=AGENT,
    definition=PromptAgentDefinition(
        model=MODEL,
        instructions="Answer Azure questions with the documentation tool. Be brief.",
        tools=[mcp_tool],
    ),
)

try:
    openai = project.get_openai_client(agent_name=AGENT)
    conversation = openai.conversations.create()
    response = openai.responses.create(
        conversation=conversation.id,
        input="Which Azure CLI command creates a resource group?",
    )
    print("tools:", tool_calls(response))
    print("answer:", response.output_text[:400])
    openai.conversations.delete(conversation.id)
finally:
    project.agents.delete_version(agent_name=AGENT, agent_version=agent.version)
