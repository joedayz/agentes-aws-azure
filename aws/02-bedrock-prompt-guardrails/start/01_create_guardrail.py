"""Create a Guardrail and publish version 1."""
import boto3

from config import GUARDRAIL_NAME, REGION, load_state, save_state

bedrock = boto3.client("bedrock", region_name=REGION)

if "guardrail_id" in load_state():
    raise SystemExit("Guardrail already created. Run cleanup.py first to recreate it.")

# TODO: call bedrock.create_guardrail() with contentPolicyConfig, topicPolicyConfig, sensitiveInformationPolicyConfig and wordPolicyConfig
raise NotImplementedError

guardrail_id = created["guardrailId"]
version = bedrock.create_guardrail_version(guardrailIdentifier=guardrail_id)["version"]
save_state(guardrail_id=guardrail_id, guardrail_version=version)
print(f"Guardrail {guardrail_id} version {version} created")
