import json
import os
from pathlib import Path

REGION = os.getenv("AWS_REGION", "us-east-1")
MODEL_ID = os.getenv("MODEL_ID", "us.amazon.nova-lite-v1:0")
LAMBDA_NAME = "course-agent-tools"  # created in lesson 04

HERE = Path(__file__).parent
LESSON_03 = [HERE.parent.parent / "03-bedrock-knowledge-bases" / d / ".state.json" for d in ("solution", "start")]


def knowledge_base_id() -> str:
    """KB id from KB_ID, or from the lesson 03 state file."""
    if os.getenv("KB_ID"):
        return os.environ["KB_ID"]
    for path in LESSON_03:
        if path.exists():
            return json.loads(path.read_text())["kb_id"]
    raise SystemExit("No Knowledge Base found. Finish lesson 03 or set KB_ID.")
