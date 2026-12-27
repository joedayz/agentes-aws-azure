"""Look inside AgentCore Memory: short-term events, long-term facts, and recall in a new session."""
import boto3

import chat

ACTOR = "ana"
client = boto3.client("bedrock-agentcore", region_name=chat.REGION)
memory_id = chat.resource_arn("memory").split("/")[-1]

# Short-term memory: raw events of each conversation.
sessions = client.list_sessions(memoryId=memory_id, actorId=ACTOR)["sessionSummaries"]
print(f"Sessions for actor '{ACTOR}': {len(sessions)}")
for s in sessions[:3]:
    # TODO: call list_events() for the session and count the events
    raise NotImplementedError
    print(f"  {s['sessionId']}: {len(events)} events")

# Long-term memory: facts the SEMANTIC strategy extracted in the background (can take about a minute).
# TODO: call retrieve_memory_records() on the namespace /users/<actor>/facts with a search query
raise NotImplementedError
print("Long-term facts:")
for r in records:
    print("  -", r["content"]["text"])

# A brand new session of the same actor can use those facts.
answer, tools = chat.ask(
    boto3.client("bedrock-agentcore", region_name=chat.REGION), chat.runtime_arn(),
    "course-new-session-" + "0" * 20, ACTOR, "What order did I ask about earlier?")
print(f"\nNew session -> tools={tools}\n{answer}")
