"""Settings and the chat client. No API keys: Entra ID through `az login`."""
import os
import re
from pathlib import Path

from agent_framework.foundry import FoundryChatClient
from azure.identity import AzureCliCredential

HERE = Path(__file__).parent
LESSON_01 = HERE.parent.parent / "01-azure-openai-foundry"
PROJECT = "support-agents"   # created in lesson 01
MODEL = "gpt-5-mini"         # deployment created in lesson 01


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


def project_endpoint() -> str:
    if os.environ.get("FOUNDRY_PROJECT_ENDPOINT"):
        return os.environ["FOUNDRY_PROJECT_ENDPOINT"]
    if not os.environ.get("ACCOUNT"):
        raise SystemExit("Complete lesson 01 first (ACCOUNT not found), or set FOUNDRY_PROJECT_ENDPOINT.")
    return f"https://{os.environ['ACCOUNT']}.services.ai.azure.com/api/projects/{PROJECT}"


def make_client() -> FoundryChatClient:
    """Chat client on the Foundry project. The agent loop runs in THIS process, not in Foundry."""
    return FoundryChatClient(project_endpoint=project_endpoint(), model=MODEL, credential=AzureCliCredential())


def tools_used(response) -> list[str]:
    """Names of the functions the agent called during one run."""
    return [c.name for m in response.messages for c in m.contents if c.type == "function_call"]


def is_text_delta(update) -> bool:
    """True for streamed text fragments.

    With agent-framework-foundry 2.1 the stream also yields the closing `response.output_text.done`
    event, which repeats the whole text. Printing every update would show the answer twice.
    """
    raw = getattr(update.raw_representation, "raw_representation", None)
    return getattr(raw, "type", "") == "response.output_text.delta"
