"""Support tools exposed as HTTP endpoints (Azure Functions, Python v2 programming model)."""
import json
import re
from pathlib import Path

import azure.functions as func

app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)  # every call needs the function key

# deploy.sh copies capstone/shared/orders.json next to this file, so both clouds use the same data.
ORDERS = json.loads((Path(__file__).parent / "orders.json").read_text())
ORDER_ID = re.compile(r"^[0-9]{4}$")  # ASCII only: \d also matches non-ASCII digits


def _json(body: dict, status: int = 200) -> func.HttpResponse:
    return func.HttpResponse(json.dumps(body), status_code=status, mimetype="application/json")


@app.route(route="orders/{order_id}", methods=["GET"])
def get_order_status(req: func.HttpRequest) -> func.HttpResponse:
    order_id = req.route_params.get("order_id", "")
    if not ORDER_ID.match(order_id):  # validate input from the agent: it is untrusted
        return _json({"error": "order_id must be 4 digits"}, 400)
    order = ORDERS.get(order_id)
    return _json({"order_id": order_id, **order} if order else {"error": f"order {order_id} not found"},
                 200 if order else 404)


@app.route(route="tickets", methods=["POST"])
def create_support_ticket(req: func.HttpRequest) -> func.HttpResponse:
    try:
        summary = str(req.get_json().get("summary", "")).strip()
    except ValueError:
        return _json({"error": "body must be JSON"}, 400)
    if not 5 <= len(summary) <= 300:
        return _json({"error": "summary must have 5 to 300 characters"}, 400)
    return _json({"ticket_id": f"TCK-{sum(map(ord, summary)) % 10000:04d}", "summary": summary}, 201)
