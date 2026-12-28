"""Settings and the project client for Foundry Agent Service. No API keys: Entra ID through `az login`."""
import os
from pathlib import Path

from azure.ai.projects import AIProjectClient
from azure.identity import DefaultAzureCredential

HERE = Path(__file__).parent
LESSON_01 = HERE.parent.parent / "01-azure-openai-foundry"
LESSON_03 = HERE.parent.parent / "03-ai-search-rag"

PROJECT = "support-agents"        # created in lesson 01
MODEL = "gpt-5-mini"              # deployment created in lesson 01
SEARCH_CONNECTION = "course-search"
SEARCH_INDEX = "handbook"         # built in lesson 03


def _load_env_files() -> None:
    """Read the .azure.env of lesson 01 without overriding real environment variables."""
    for path in (HERE / ".azure.env", LESSON_01 / "solution" / ".azure.env", LESSON_01 / "start" / ".azure.env"):
        if path.exists():
            for line in path.read_text().splitlines():
                key, _, value = line.partition("=")
                if key and not key.startswith("#"):
                    os.environ.setdefault(key.strip(), value.strip())
            break


_load_env_files()
ACCOUNT = os.environ.get("ACCOUNT")


def project_endpoint() -> str:
    if os.environ.get("FOUNDRY_PROJECT_ENDPOINT"):
        return os.environ["FOUNDRY_PROJECT_ENDPOINT"]
    if not ACCOUNT:
        raise SystemExit("Complete lesson 01 first (ACCOUNT not found), or set FOUNDRY_PROJECT_ENDPOINT.")
    return f"https://{ACCOUNT}.services.ai.azure.com/api/projects/{PROJECT}"


def get_project() -> AIProjectClient:
    return AIProjectClient(endpoint=project_endpoint(), credential=DefaultAzureCredential())


def tool_calls(response) -> list[str]:
    """Names of the tools the agent used, from the response output items."""
    names = []
    for item in response.output:
        if item.type == "function_call":
            names.append(f"function:{item.name}")
        elif item.type.endswith("_call"):  # azure_ai_search_call, code_interpreter_call, mcp_call, ...
            names.append(item.type.removesuffix("_call"))
    return names
