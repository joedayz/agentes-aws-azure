"""Function calling: one complete tool round trip, the base of every agent."""
import json

from config import DEPLOYMENT, get_client

client = get_client()

TOOLS = [{
    "type": "function",
    "function": {
        "name": "get_order_status",
        "description": "Get the status and delivery estimate of an order.",
        "parameters": {
            "type": "object",
            "properties": {"order_id": {"type": "string", "description": "Order number, e.g. 1001"}},
            "required": ["order_id"],
        },
    },
}]

ORDERS = {"1001": {"status": "shipped", "eta": "2 days"}, "1002": {"status": "processing", "eta": "5 days"}}


def get_order_status(order_id: str) -> dict:
    return ORDERS.get(order_id, {"error": "order not found"})


messages = [{"role": "user", "content": "Where is order 1002 and when does it arrive?"}]
first = client.chat.completions.create(model=DEPLOYMENT, messages=messages, tools=TOOLS, max_completion_tokens=1000)
message = first.choices[0].message
print("finish_reason:", first.choices[0].finish_reason)

if message.tool_calls:
    messages.append(message)  # keep the assistant turn that contains the tool calls
    # >>> SOLUTION: run each tool call and append a {"role": "tool", "tool_call_id", "content"} message with the JSON result
    for call in message.tool_calls:
        args = json.loads(call.function.arguments)
        print("model asked for:", call.function.name, args)
        result = get_order_status(**args)
        messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(result)})
    # <<< SOLUTION
    final = client.chat.completions.create(model=DEPLOYMENT, messages=messages, tools=TOOLS, max_completion_tokens=1000)
    print(final.choices[0].message.content)
