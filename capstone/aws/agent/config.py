"""Settings from the Terraform outputs. Nothing is hard-coded and no secret is needed (IAM credentials)."""
import json
import os
import subprocess
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).parent
INFRA = HERE.parent / "infra"
SHARED = HERE.parent.parent / "shared"
MODEL_ID = os.getenv("MODEL_ID", "us.amazon.nova-lite-v1:0")


KEYS = ["region", "knowledge_base_id", "data_source_id", "lambda_name", "guardrail_id", "guardrail_version"]


@lru_cache(maxsize=1)
def outputs() -> dict:
    """Terraform outputs. In CI there is no local state, so CAPSTONE_<KEY> environment variables win."""
    from_env = {key: os.environ[f"CAPSTONE_{key.upper()}"] for key in KEYS if os.environ.get(f"CAPSTONE_{key.upper()}")}
    if len(from_env) == len(KEYS):
        return from_env
    result = subprocess.run(["terraform", "output", "-json"], cwd=INFRA, capture_output=True, text=True, check=True)
    values = {key: item["value"] for key, item in json.loads(result.stdout).items()}
    if not values:
        raise SystemExit("No Terraform outputs. Run ../deploy.sh first.")
    return values
