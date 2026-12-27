import os

from strands.models.bedrock import BedrockModel

# Nova Lite is available in every account. Override with the MODEL_ID environment variable.
MODEL_ID = os.getenv("MODEL_ID", "us.amazon.nova-lite-v1:0")


def load_model() -> BedrockModel:
    """Get Bedrock model client using IAM credentials."""
    return BedrockModel(model_id=MODEL_ID)
