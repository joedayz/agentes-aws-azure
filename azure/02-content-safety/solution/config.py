"""Connection settings and an authenticated client. No API keys: it uses your `az login` identity."""
import os
from pathlib import Path

from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from openai import AzureOpenAI

API_VERSION = "2025-04-01-preview"


def _load_env_file() -> None:
    """Read .azure.env (here or in lesson 01) without overriding real environment variables."""
    here = Path(__file__).parent
    lesson_01 = here.parent.parent / "01-azure-openai-foundry"
    for path in (here / ".azure.env", lesson_01 / "solution" / ".azure.env", lesson_01 / "start" / ".azure.env"):
        if path.exists():
            for line in path.read_text().splitlines():
                key, _, value = line.partition("=")
                if key and not key.startswith("#"):
                    os.environ.setdefault(key.strip(), value.strip())
            break


_load_env_file()
ENDPOINT = os.environ.get("AZURE_OPENAI_ENDPOINT")
DEPLOYMENT = os.environ.get("AZURE_OPENAI_DEPLOYMENT", "gpt-5-mini")


def get_client() -> AzureOpenAI:
    if not ENDPOINT:
        raise SystemExit("AZURE_OPENAI_ENDPOINT is not set. Run 01_create_resources.sh first.")
    # >>> SOLUTION: build a token provider with DefaultAzureCredential for the scope https://cognitiveservices.azure.com/.default and pass it as azure_ad_token_provider
    token_provider = get_bearer_token_provider(DefaultAzureCredential(), "https://cognitiveservices.azure.com/.default")
    return AzureOpenAI(azure_endpoint=ENDPOINT, azure_ad_token_provider=token_provider, api_version=API_VERSION)
    # <<< SOLUTION


def get_safety_client():
    """Content Safety client on the same Foundry resource. Same Entra ID identity, no keys."""
    from azure.ai.contentsafety import ContentSafetyClient

    return ContentSafetyClient(ENDPOINT, DefaultAzureCredential())


def rest_post(path: str, body: dict, api_version: str = "2024-09-01") -> dict:
    """Call a Content Safety REST operation that the Python SDK does not wrap yet."""
    import httpx

    token = DefaultAzureCredential().get_token("https://cognitiveservices.azure.com/.default").token
    response = httpx.post(
        f"{ENDPOINT.rstrip('/')}{path}", params={"api-version": api_version},
        headers={"Authorization": f"Bearer {token}"}, json=body, timeout=30)
    response.raise_for_status()
    return response.json()
