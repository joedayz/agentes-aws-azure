import json
import os
from pathlib import Path

REGION = os.getenv("AWS_REGION", "us-east-1")
MODEL_ID = os.getenv("MODEL_ID", "us.amazon.nova-lite-v1:0")
GUARDRAIL_NAME = "course-guardrail"
PROMPT_NAME = "course-summarizer"
STATE_FILE = Path(__file__).parent / ".state.json"  # ids of created resources (git-ignored)


def load_state() -> dict:
    return json.loads(STATE_FILE.read_text()) if STATE_FILE.exists() else {}


def save_state(**values) -> None:
    STATE_FILE.write_text(json.dumps({**load_state(), **values}, indent=2))
