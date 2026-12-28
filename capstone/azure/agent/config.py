"""Settings from the Bicep outputs (.capstone.env). Every service uses Entra ID through `az login`."""
import os
import subprocess
from functools import lru_cache
from pathlib import Path

from azure.identity import AzureCliCredential, get_bearer_token_provider
from openai import AzureOpenAI

HERE = Path(__file__).parent
SHARED = HERE.parent.parent / "shared"
ENV_FILE = HERE.parent / ".capstone.env"
CHAT_MODEL = "gpt-5-mini"
EMBEDDING_MODEL = "text-embedding-3-small"
INDEX_NAME = "handbook"

if ENV_FILE.exists():
    for line in ENV_FILE.read_text().splitlines():
        key, _, value = line.partition("=")
        if key and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip())


def env(name: str) -> str:
    if not os.environ.get(name):
        raise SystemExit(f"{name} is not set. Run ../deploy.sh first.")
    return os.environ[name]


@lru_cache(maxsize=1)
def credential() -> AzureCliCredential:
    return AzureCliCredential()


@lru_cache(maxsize=1)
def openai_client() -> AzureOpenAI:
    token = get_bearer_token_provider(credential(), "https://cognitiveservices.azure.com/.default")
    return AzureOpenAI(azure_endpoint=env("OPENAI_ENDPOINT"), azure_ad_token_provider=token,
                       api_version="2025-04-01-preview")


@lru_cache(maxsize=1)
def function_key() -> str:
    """Function App key read at runtime with the Azure CLI. It stays in memory only."""
    result = subprocess.run(["az", "functionapp", "keys", "list", "-g", env("RG"), "-n", env("FUNCTION_APP"),
                             "--query", "functionKeys.default", "-o", "tsv"], capture_output=True, text=True, check=True)
    return result.stdout.strip()
