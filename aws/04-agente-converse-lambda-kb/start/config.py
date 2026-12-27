import json
import os
from pathlib import Path

import boto3

REGION = os.getenv("AWS_REGION", "us-east-1")
MODEL_ID = os.getenv("MODEL_ID", "us.amazon.nova-lite-v1:0")
ACCOUNT_ID = boto3.client("sts").get_caller_identity()["Account"]

PREFIX = "course-agent"
LAMBDA_NAME = f"{PREFIX}-tools"
LAMBDA_ROLE = f"{PREFIX}-lambda-role"

HERE = Path(__file__).parent
STATE_FILE = HERE / ".state.json"
LESSON_03 = [HERE.parent.parent / "03-bedrock-knowledge-bases" / d / ".state.json" for d in ("solution", "start")]


def load_state() -> dict:
    return json.loads(STATE_FILE.read_text()) if STATE_FILE.exists() else {}


def save_state(**values) -> None:
    STATE_FILE.write_text(json.dumps({**load_state(), **values}, indent=2))


def knowledge_base_id() -> str:
    """KB id from KB_ID, or from the lesson 03 state file."""
    if os.getenv("KB_ID"):
        return os.environ["KB_ID"]
    for path in LESSON_03:
        if path.exists():
            return json.loads(path.read_text())["kb_id"]
    raise SystemExit("No Knowledge Base found. Finish lesson 03 or set KB_ID.")
