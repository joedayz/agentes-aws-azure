"""Tools Lambda. The agent invokes it directly with {"tool": name, "input": {...}}."""

ORDERS = {
    "1001": {"status": "shipped", "eta": "2 days"},
    "1002": {"status": "processing", "eta": "5 days"},
}


def get_order_status(order_id: str) -> dict:
    order = ORDERS.get(str(order_id))
    if not order:
        return {"found": False, "message": f"Order {order_id} was not found."}
    return {"found": True, "order_id": str(order_id), **order}


def create_support_ticket(summary: str) -> dict:
    return {"ticket_id": f"TCK-{sum(map(ord, summary)) % 10000:04d}", "summary": summary}


TOOLS = {"get_order_status": get_order_status, "create_support_ticket": create_support_ticket}


def lambda_handler(event, context):
    tool = TOOLS.get(event.get("tool"))
    if tool is None:
        return {"error": f"Unknown tool {event.get('tool')}"}
    try:
        return tool(**event.get("input", {}))
    except TypeError as e:  # wrong or missing arguments from the model
        return {"error": str(e)}
