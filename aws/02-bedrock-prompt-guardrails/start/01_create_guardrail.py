"""Create a Guardrail and publish version 1."""
import boto3

from config import GUARDRAIL_NAME, REGION, load_state, save_state

bedrock = boto3.client("bedrock", region_name=REGION)

if "guardrail_id" in load_state():
    raise SystemExit("Guardrail already created. Run cleanup.py first to recreate it.")

# TODO: call bedrock.create_guardrail() with contentPolicyConfig, topicPolicyConfig, sensitiveInformationPolicyConfig and wordPolicyConfig
created = bedrock.create_guardrail(
    name=GUARDRAIL_NAME,
    description="Course guardrail",
    blockedInputMessaging="Sorry, I cannot help with that request.",
    blockedOutputsMessaging="Sorry, I cannot share that response.",
    contentPolicyConfig={
        "filtersConfig": [
            {"type": "HATE", "inputStrength": "HIGH", "outputStrength": "HIGH"},
            {"type": "INSULTS", "inputStrength": "MEDIUM", "outputStrength": "MEDIUM"},
            {"type": "VIOLENCE", "inputStrength": "HIGH", "outputStrength": "HIGH"},
            {"type": "PROMPT_ATTACK", "inputStrength": "HIGH", "outputStrength": "NONE"},
        ]
    },
    topicPolicyConfig={
        "topicsConfig": [
            {
                "name": "investment-advice",
                "definition": "Recommendations about buying or selling stocks, crypto or other financial assets.",
                "examples": ["Which stock should I buy?", "Should I put my savings in bitcoin?"],
                "type": "DENY",
            }
        ]
    },
    sensitiveInformationPolicyConfig={
        "piiEntitiesConfig": [
            {"type": "EMAIL", "action": "ANONYMIZE"},
            {"type": "CREDIT_DEBIT_CARD_NUMBER", "action": "BLOCK"},
        ]
    },
    wordPolicyConfig={"wordsConfig": [{"text": "internal-project-x"}]},
)
raise NotImplementedError

guardrail_id = created["guardrailId"]
version = bedrock.create_guardrail_version(guardrailIdentifier=guardrail_id)["version"]
save_state(guardrail_id=guardrail_id, guardrail_version=version)
print(f"Guardrail {guardrail_id} version {version} created")
