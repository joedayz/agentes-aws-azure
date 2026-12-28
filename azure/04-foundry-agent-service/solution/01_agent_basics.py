"""Create an agent, talk to it in a conversation, and publish a new version."""
from azure.ai.projects.models import PromptAgentDefinition

from config import MODEL, get_project

AGENT = "course-basic-agent"
project = get_project()

# >>> SOLUTION: call project.agents.create_version() with a PromptAgentDefinition (model and instructions)
v1 = project.agents.create_version(
    agent_name=AGENT,
    definition=PromptAgentDefinition(
        model=MODEL,
        instructions="You are a support assistant for Joedayz Cloud. Answer in one short sentence.",
    ),
)
# <<< SOLUTION
print(f"created {v1.name} version {v1.version}")

try:
    openai = project.get_openai_client(agent_name=AGENT)

    # >>> SOLUTION: create a conversation and send two messages with responses.create(conversation=..., input=...)
    conversation = openai.conversations.create()
    first = openai.responses.create(conversation=conversation.id, input="Hi, my name is Ana and my order is 1001.")
    second = openai.responses.create(conversation=conversation.id, input="What is my name and my order number?")
    # <<< SOLUTION
    print("turn 1:", first.output_text)
    print("turn 2:", second.output_text, "<- same conversation, the history is kept by the service")

    # A new conversation starts empty: the agent does not remember Ana.
    other = openai.conversations.create()
    print("new conversation:", openai.responses.create(conversation=other.id, input="What is my name?").output_text)

    # Each create_version publishes an immutable version. Conversations use the latest one by default.
    v2 = project.agents.create_version(
        agent_name=AGENT,
        definition=PromptAgentDefinition(model=MODEL, instructions="Always answer in Spanish, in one short sentence."),
    )
    print(f"\nversion {v2.version}:", openai.responses.create(
        conversation=openai.conversations.create().id, input="What is an AI agent?").output_text)
    print("versions:", [v.version for v in project.agents.list_versions(agent_name=AGENT)])

    for c in (conversation, other):
        openai.conversations.delete(c.id)
finally:
    # >>> SOLUTION: delete every version of the agent with project.agents.delete_version()
    for v in list(project.agents.list_versions(agent_name=AGENT)):
        project.agents.delete_version(agent_name=AGENT, agent_version=v.version)
    # <<< SOLUTION
    print("agent deleted")
