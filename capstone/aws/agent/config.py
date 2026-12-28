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


@lru_cache(maxsize=1)
def outputs() -> dict:
    result = subprocess.run(["terraform", "output", "-json"], cwd=INFRA, capture_output=True, text=True, check=True)
    values = {key: item["value"] for key, item in json.loads(result.stdout).items()}
    if not values:
        raise SystemExit("No Terraform outputs. Run ../deploy.sh first.")
    return values
