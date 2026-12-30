"""Support tools exposed as HTTP endpoints (Azure Functions, Python v2 programming model)."""
import json
import re

import azure.functions as func

app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)  # every call needs the function key

ORDERS = {"1001": {"status": "shipped", "eta": "2 days"}, "1002": {"status": "processing", "eta": "5 days"}}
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


# TODO: add the POST route "tickets" (function create_support_ticket). Read {"summary": ...} with req.get_json(),
#       return 400 when the body is not JSON or the summary is not 5 to 300 characters,
#       and 201 with {"ticket_id": "TCK-<4 digits>", "summary": ...} when it is valid.
