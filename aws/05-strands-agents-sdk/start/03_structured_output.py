"""Ask the agent for a typed result instead of free text."""
from pydantic import BaseModel, Field
from strands import Agent
from strands.models import BedrockModel

from config import MODEL_ID, REGION


class TicketTriage(BaseModel):
    """Triage of a support message."""

    category: str = Field(description="One of: billing, shipping, technical, other")
    priority: str = Field(description="One of: low, medium, high")
    summary: str = Field(description="One sentence summary")


agent = Agent(model=BedrockModel(model_id=MODEL_ID, region_name=REGION), callback_handler=None)

# TODO: call the agent with structured_output_model=TicketTriage and read result.structured_output
raise NotImplementedError
print(type(triage).__name__, triage.model_dump())
