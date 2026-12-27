import os
from functools import lru_cache

from bedrock_agentcore.runtime import BedrockAgentCoreApp
from mcp_proxy_for_aws.client import aws_iam_streamablehttp_client
from strands import Agent
from strands.agent.conversation_manager.null_conversation_manager import NullConversationManager
from strands.tools.mcp import MCPClient

from memory.session import get_memory_session_manager
from model.load import load_model
from parse import parse_payload

SYSTEM_PROMPT = (
    "You are a support assistant for Joedayz Cloud. Use get_order_status for order questions and "
    "create_support_ticket when the user asks to open a ticket, and search_policies for company policies (vacation, remote work, security). If the answer is not in a tool result, "
    "say you do not know. Answer briefly and do not show your reasoning."
)

REGION = os.getenv("AWS_REGION", "us-east-1")
# The CLI injects the Gateway URL as AGENTCORE_GATEWAY_<NAME>_URL.
GATEWAY_URL = os.getenv("AGENTCORE_GATEWAY_SUPPORTTOOLS_URL")


def _gateway_tools() -> list:
    """Tools served by the AgentCore Gateway (Lambda target), signed with SigV4."""
    if not GATEWAY_URL:
        return []  # local dev without a Gateway
    # >>> SOLUTION: append /mcp to the Gateway URL and return an MCPClient built with aws_iam_streamablehttp_client(endpoint, aws_region, aws_service="bedrock-agentcore")
    endpoint = GATEWAY_URL.rstrip("/")
    if not endpoint.endswith("/mcp"):
        endpoint += "/mcp"
    return [MCPClient(lambda: aws_iam_streamablehttp_client(
        endpoint=endpoint, aws_region=REGION, aws_service="bedrock-agentcore"))]
    # <<< SOLUTION


@lru_cache(maxsize=128)
def _get_agent(session_id: str, actor_id: str) -> Agent:
    """One agent per session. Memory is stored in AgentCore Memory, not in this process."""
    # >>> SOLUTION: return an Agent with the model, the AgentCore Memory session manager, NullConversationManager, the system prompt and the Gateway tools
    return Agent(
        model=load_model(),
        session_manager=get_memory_session_manager(session_id, actor_id),
        conversation_manager=NullConversationManager(),
        system_prompt=SYSTEM_PROMPT,
        tools=_gateway_tools(),
    )
    # <<< SOLUTION


def create_app():
    app = BedrockAgentCoreApp()
    log = app.logger

    @app.entrypoint
    async def invoke(payload, context):
        session_id = getattr(context, "session_id", None) or "default-session"
        prompt, actor_id = parse_payload(payload)
        log.info(f"Invoking with session_id={session_id} and actor_id={actor_id}")

        agent = _get_agent(session_id, actor_id)
        async for event in agent.stream_async(prompt):
            if not isinstance(event, dict) or "event" not in event:
                continue
            cbs = event["event"].get("contentBlockStart")
            if cbs is not None and not cbs.get("start"):
                continue
            yield event

    return app


app = create_app()

if __name__ == "__main__":
    app.run()
