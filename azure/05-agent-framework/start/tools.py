"""Support tools. Same data as AWS lesson 05, written with the Agent Framework @tool decorator."""
from typing import Annotated

from agent_framework import tool
from pydantic import Field

ORDERS = {"1001": {"status": "shipped", "eta": "2 days"}, "1002": {"status": "processing", "eta": "5 days"}}
POLICIES = {
    "vacation": "30 paid vacation days per year; request 15 days in advance; carry over up to 10 days.",
    "remote": "Remote work up to 3 days per week; Tuesday and Wednesday on-site; 80 USD monthly internet stipend.",
    "security": "Report incidents within 1 hour to security@joedayz.example; rotate credentials within 24 hours.",
}


# TODO: decorate the three functions with @tool. Annotated + Field(description=...) becomes the parameter schema, the docstring the tool description.
raise NotImplementedError
