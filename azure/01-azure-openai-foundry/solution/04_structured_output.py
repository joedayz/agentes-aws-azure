"""Structured output: get a typed object instead of free text."""
from pydantic import BaseModel, Field

from config import DEPLOYMENT, get_client


class TicketTriage(BaseModel):
    category: str = Field(description="One of: billing, shipping, technical, other")
    priority: str = Field(description="One of: low, medium, high")
    summary: str = Field(description="One sentence summary")


client = get_client()

# >>> SOLUTION: call client.chat.completions.parse() with response_format=TicketTriage and read message.parsed
completion = client.chat.completions.parse(
    model=DEPLOYMENT,
    messages=[
        {"role": "system", "content": "Triage the customer message."},
        {"role": "user", "content": "I was charged twice for order 1002 and I need this fixed today!"},
    ],
    response_format=TicketTriage,
    max_completion_tokens=1000,
)
triage = completion.choices[0].message.parsed
# <<< SOLUTION
print(type(triage).__name__, triage.model_dump())
