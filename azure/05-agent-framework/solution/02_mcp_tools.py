"""MCP tools: a local server over stdio and the remote Microsoft Learn server over HTTP."""
import asyncio
import sys
from pathlib import Path

from agent_framework import Agent, MCPStdioTool, MCPStreamableHTTPTool

from config import make_client, tools_used

SERVER = str(Path(__file__).with_name("mcp_server.py"))


async def main() -> None:
    # >>> SOLUTION: create an MCPStdioTool that runs mcp_server.py with sys.executable, and an MCPStreamableHTTPTool for https://learn.microsoft.com/api/mcp
    shipping = MCPStdioTool(name="shipping", command=sys.executable, args=[SERVER])
    learn = MCPStreamableHTTPTool(name="mslearn", url="https://learn.microsoft.com/api/mcp")
    # <<< SOLUTION

    # `async with` starts the MCP connections and closes them at the end.
    async with shipping, learn:
        agent = Agent(client=make_client(), instructions="Use your tools. Be brief.", tools=[shipping, learn])
        for question in ["Who delivers order 1002 and what is its tracking URL?",
                         "Which Azure CLI command creates a resource group?"]:
            response = await agent.run(question)
            print(f"Q: {question}\n   tools: {tools_used(response)}\n   A: {response.text[:300]}\n")


if __name__ == "__main__":
    asyncio.run(main())
