"""Connection settings and an authenticated client. No API keys: it uses your `az login` identity."""
import os
from pathlib import Path

from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from openai import AzureOpenAI

API_VERSION = "2025-04-01-preview"


def _load_env_file() -> None:
    """Read .azure.env written by 01_create_resources.sh, without overriding real environment variables."""
    path = Path(__file__).parent / ".azure.env"
    if path.exists():
        for line in path.read_text().splitlines():
            key, _, value = line.partition("=")
            if key and not key.startswith("#"):
                os.environ.setdefault(key.strip(), value.strip())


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
