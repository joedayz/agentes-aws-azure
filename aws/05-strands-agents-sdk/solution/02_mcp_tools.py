"""Use tools from an MCP server. The agent does not know where the tools run."""
import re
import sys
from pathlib import Path

from mcp import StdioServerParameters, stdio_client
from strands import Agent
from strands.models import BedrockModel
from strands.tools.mcp import MCPClient

from config import MODEL_ID, REGION

SERVER = str(Path(__file__).with_name("mcp_server.py"))

# >>> SOLUTION: create an MCPClient that starts mcp_server.py with stdio_client and StdioServerParameters(command=sys.executable)
mcp_client = MCPClient(lambda: stdio_client(StdioServerParameters(command=sys.executable, args=[SERVER])))
# <<< SOLUTION

with mcp_client:
    tools = mcp_client.list_tools_sync()
    print("MCP tools:", [t.tool_name for t in tools])
    agent = Agent(model=BedrockModel(model_id=MODEL_ID, region_name=REGION), tools=tools, callback_handler=None)
    result = agent("Who delivers order 1002 and what is its tracking URL?")
    # some models wrap reasoning in <thinking> tags; remove it for display
    print(re.sub(r"<thinking>.*?</thinking>", "", str(result), flags=re.S).strip())
