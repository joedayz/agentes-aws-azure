import json
import os
from pathlib import Path

import boto3

REGION = os.getenv("AWS_REGION", "us-east-1")
GEN_MODEL_ID = os.getenv("MODEL_ID", "us.amazon.nova-lite-v1:0")
EMBED_MODEL_ID = "amazon.titan-embed-text-v2:0"
EMBED_DIMENSIONS = 1024

ACCOUNT_ID = boto3.client("sts").get_caller_identity()["Account"]
PREFIX = "course-kb"
DOCS_BUCKET = f"{PREFIX}-docs-{ACCOUNT_ID}"
VECTOR_BUCKET = f"{PREFIX}-vectors-{ACCOUNT_ID}"
VECTOR_INDEX = "docs-index"
ROLE_NAME = f"{PREFIX}-role"
KB_NAME = f"{PREFIX}-handbook"

DOCS_DIR = Path(__file__).parent / "docs"
STATE_FILE = Path(__file__).parent / ".state.json"


def load_state() -> dict:
    return json.loads(STATE_FILE.read_text()) if STATE_FILE.exists() else {}


def save_state(**values) -> None:
    STATE_FILE.write_text(json.dumps({**load_state(), **values}, indent=2))
