"""Settings for lesson 06. Endpoints come from .func.env; the function key is read at runtime, never stored."""
import os
import subprocess
from functools import lru_cache
from pathlib import Path

from agent_framework.foundry import FoundryChatClient
from azure.identity import AzureCliCredential

HERE = Path(__file__).parent
LESSON_01 = HERE.parent.parent / "01-azure-openai-foundry"
PROJECT = "support-agents"
MODEL = "gpt-5-mini"


def _load(path: Path) -> None:
    for line in path.read_text().splitlines():
        key, _, value = line.partition("=")
        if key and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("'\""))


for candidate in (LESSON_01 / "solution" / ".azure.env", LESSON_01 / "start" / ".azure.env"):
    if candidate.exists():
        _load(candidate)
        break
if (HERE / ".func.env").exists():
    _load(HERE / ".func.env")

FUNCTIONS_BASE_URL = os.environ.get("FUNCTIONS_BASE_URL", "")
ESCALATION_URL = os.environ.get("ESCALATION_URL", "")


@lru_cache(maxsize=1)
def function_key() -> str:
    """The Function App default key, from FUNCTION_KEY or from the Azure CLI. It is kept only in memory."""
    if os.environ.get("FUNCTION_KEY"):
        return os.environ["FUNCTION_KEY"]
    result = subprocess.run(
        ["az", "functionapp", "keys", "list", "-g", os.environ["RG"], "-n", os.environ["FUNCAPP"],
         "--query", "functionKeys.default", "-o", "tsv"],
        capture_output=True, text=True, check=True)
    return result.stdout.strip()


def make_client() -> FoundryChatClient:
    endpoint = f"https://{os.environ['ACCOUNT']}.services.ai.azure.com/api/projects/{PROJECT}"
    return FoundryChatClient(project_endpoint=endpoint, model=MODEL, credential=AzureCliCredential())


def tools_used(response) -> list[str]:
    return [c.name for m in response.messages for c in m.contents if c.type == "function_call"]
