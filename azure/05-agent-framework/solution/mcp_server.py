"""A tiny MCP server exposing two tools over stdio (mcp 2.x)."""
from mcp.server.mcpserver import MCPServer

mcp = MCPServer("shipping-tools")
CARRIERS = {"1001": "FastShip", "1002": "AirParcel"}


@mcp.tool()
def get_carrier(order_id: str) -> str:
    """Return the carrier that delivers an order."""
    return CARRIERS.get(order_id, "unknown")


@mcp.tool()
def get_tracking_url(carrier: str, order_id: str) -> str:
    """Return a tracking URL for an order and carrier."""
    return f"https://tracking.example.com/{carrier.lower()}/{order_id}"


if __name__ == "__main__":
    mcp.run(transport="stdio")
