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

# >>> SOLUTION: call the agent with structured_output_model=TicketTriage and read result.structured_output
result = agent(
    "Customer says: I was charged twice for order 1002 and I need this fixed today!",
    structured_output_model=TicketTriage,
)
triage = result.structured_output
# <<< SOLUTION
print(type(triage).__name__, triage.model_dump())
