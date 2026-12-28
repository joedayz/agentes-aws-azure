"""Settings for lesson 08. It uses the resources deployed with Bicep (.iac.env), not the ones of lesson 01."""
import os
import subprocess
from pathlib import Path

from agent_framework.foundry import FoundryChatClient
from azure.identity import AzureCliCredential

HERE = Path(__file__).parent
MODEL = "gpt-5-mini"

env_file = HERE / ".iac.env"
if env_file.exists():
    for line in env_file.read_text().splitlines():
        key, _, value = line.partition("=")
        if key and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip())

PROJECT_ENDPOINT = os.environ.get("FOUNDRY_PROJECT_ENDPOINT", "")


def make_client() -> FoundryChatClient:
    if not PROJECT_ENDPOINT:
        raise SystemExit("Run 01_deploy.sh first (FOUNDRY_PROJECT_ENDPOINT not found).")
    return FoundryChatClient(project_endpoint=PROJECT_ENDPOINT, model=MODEL, credential=AzureCliCredential())


def insights_connection_string() -> str:
    """Application Insights connection string, read at runtime from Azure (it is not stored in files)."""
    if os.environ.get("APPLICATIONINSIGHTS_CONNECTION_STRING"):
        return os.environ["APPLICATIONINSIGHTS_CONNECTION_STRING"]
    result = subprocess.run(
        ["az", "monitor", "app-insights", "component", "show", "-g", os.environ["RG_IAC"],
         "-a", os.environ["INSIGHTS"], "--query", "connectionString", "-o", "tsv"],
        capture_output=True, text=True, check=True)
    return result.stdout.strip()


def tools_used(response) -> list[str]:
    return [c.name for m in response.messages for c in m.contents if c.type == "function_call"]
