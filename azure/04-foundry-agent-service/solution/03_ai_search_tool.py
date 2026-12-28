"""The agent searches the lesson 03 index by itself and cites its sources."""
import re

from azure.ai.projects.models import (AISearchIndexResource, AzureAISearchQueryType, AzureAISearchTool,
                                      AzureAISearchToolResource, PromptAgentDefinition)

from config import MODEL, SEARCH_CONNECTION, SEARCH_INDEX, get_project, tool_calls

AGENT = "course-search-agent"
project = get_project()

# >>> SOLUTION: resolve the connection id with project.connections.get() and build an AzureAISearchTool for the index with query_type VECTOR_SEMANTIC_HYBRID
connection = project.connections.get(SEARCH_CONNECTION)
search_tool = AzureAISearchTool(
    azure_ai_search=AzureAISearchToolResource(indexes=[
        AISearchIndexResource(
            project_connection_id=connection.id,
            index_name=SEARCH_INDEX,
            query_type=AzureAISearchQueryType.VECTOR_SEMANTIC_HYBRID,
            top_k=3,
        )
    ])
)
# <<< SOLUTION
agent = project.agents.create_version(
    agent_name=AGENT,
    definition=PromptAgentDefinition(
        model=MODEL,
        instructions=("You answer questions about Joedayz Cloud policies using ONLY the search tool. "
                      "If the tool returns nothing relevant, say you do not know. Be brief."),
        tools=[search_tool],
    ),
)

try:
    openai = project.get_openai_client(agent_name=AGENT)
    for question in ["How many holidays am I entitled to annually?", "What is the CEO's salary?"]:
        conversation = openai.conversations.create()
        response = openai.responses.create(conversation=conversation.id, input=question, tool_choice="required")
        # Each url_citation carries the title of the indexed document that supports the answer.
        sources = {a.title for item in response.output if item.type == "message"
                   for part in item.content for a in (getattr(part, "annotations", None) or [])
                   if a.type == "url_citation"}
        answer = re.sub(r"【[^】]*】", "", response.output_text).strip()  # drop the inline citation markers
        print(f"Q: {question}\n   tools: {tool_calls(response)}\n   A: {answer}\n   sources: {sorted(sources)}\n")
        openai.conversations.delete(conversation.id)
finally:
    project.agents.delete_version(agent_name=AGENT, agent_version=agent.version)
