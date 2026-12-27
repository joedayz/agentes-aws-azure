"""Connection settings and clients. No API keys: everything uses your `az login` identity."""
import os
from pathlib import Path

from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from openai import AzureOpenAI

API_VERSION = "2025-04-01-preview"
HERE = Path(__file__).parent
LESSON_01 = HERE.parent.parent / "01-azure-openai-foundry"


def _load_env_files() -> None:
    """Read .azure.env (lesson 01) and .search.env (this lesson) without overriding real environment variables."""
    for candidates in (
        (HERE / ".azure.env", LESSON_01 / "solution" / ".azure.env", LESSON_01 / "start" / ".azure.env"),
        (HERE / ".search.env",),
    ):
        for path in candidates:
            if path.exists():
                for line in path.read_text().splitlines():
                    key, _, value = line.partition("=")
                    if key and not key.startswith("#"):
                        os.environ.setdefault(key.strip(), value.strip())
                break


_load_env_files()
ENDPOINT = os.environ.get("AZURE_OPENAI_ENDPOINT")
DEPLOYMENT = os.environ.get("AZURE_OPENAI_DEPLOYMENT", "gpt-5-mini")
EMBEDDING_DEPLOYMENT = "text-embedding-3-small"
EMBEDDING_DIMENSIONS = 1536
SEARCH_ENDPOINT = os.environ.get("SEARCH_ENDPOINT")
INDEX_NAME = "handbook"
DOCS_DIR = HERE / "docs"


def get_credential() -> DefaultAzureCredential:
    return DefaultAzureCredential()


def get_client() -> AzureOpenAI:
    """Azure OpenAI client that authenticates with Entra ID (see lesson 01)."""
    if not ENDPOINT:
        raise SystemExit("AZURE_OPENAI_ENDPOINT is not set. Complete lesson 01 first.")
    token_provider = get_bearer_token_provider(get_credential(), "https://cognitiveservices.azure.com/.default")
    return AzureOpenAI(azure_endpoint=ENDPOINT, azure_ad_token_provider=token_provider, api_version=API_VERSION)


def embed(texts: list[str]) -> list[list[float]]:
    """Embeddings for a batch of texts, in the same order."""
    response = get_client().embeddings.create(model=EMBEDDING_DEPLOYMENT, input=texts)
    return [item.embedding for item in response.data]


def require_search() -> str:
    if not SEARCH_ENDPOINT:
        raise SystemExit("SEARCH_ENDPOINT is not set. Run 01_create_search.sh first.")
    return SEARCH_ENDPOINT
