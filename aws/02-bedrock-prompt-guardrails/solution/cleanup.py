"""Delete the Guardrail and the Prompt created in this lesson."""
import boto3
from botocore.exceptions import ClientError

from config import REGION, STATE_FILE, load_state

state = load_state()
bedrock = boto3.client("bedrock", region_name=REGION)
agent = boto3.client("bedrock-agent", region_name=REGION)

for label, delete in [
    ("guardrail", lambda: bedrock.delete_guardrail(guardrailIdentifier=state["guardrail_id"])),
    ("prompt", lambda: agent.delete_prompt(promptIdentifier=state["prompt_id"])),
]:
    if f"{label}_id" not in state:
        print(f"{label}: nothing to delete")
        continue
    try:
        delete()
        print(f"{label}: deleted")
    except ClientError as e:
        print(f"{label}: {e.response['Error']['Code']}")

STATE_FILE.unlink(missing_ok=True)
