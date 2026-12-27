"""Structured output: get a typed object instead of free text."""
from pydantic import BaseModel, Field

from config import DEPLOYMENT, get_client


class TicketTriage(BaseModel):
    category: str = Field(description="One of: billing, shipping, technical, other")
    priority: str = Field(description="One of: low, medium, high")
    summary: str = Field(description="One sentence summary")


client = get_client()

# TODO: call client.chat.completions.parse() with response_format=TicketTriage and read message.parsed
raise NotImplementedError
print(type(triage).__name__, triage.model_dump())
