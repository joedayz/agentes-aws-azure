"""Create the handbook index (hybrid + semantic + vectorizer) and upload the shared documents."""
import re

from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (AzureOpenAIVectorizer, AzureOpenAIVectorizerParameters,
                                                   HnswAlgorithmConfiguration, SearchableField, SearchField,
                                                   SearchFieldDataType, SearchIndex, SemanticConfiguration,
                                                   SemanticField, SemanticPrioritizedFields, SemanticSearch,
                                                   SimpleField, VectorSearch, VectorSearchProfile)

from config import EMBEDDING_MODEL, INDEX_NAME, SHARED, credential, env, openai_client

index = SearchIndex(
    name=INDEX_NAME,
    fields=[
        SimpleField(name="id", type=SearchFieldDataType.String, key=True),
        SearchableField(name="title", type=SearchFieldDataType.String),
        SearchableField(name="content", type=SearchFieldDataType.String),
        SimpleField(name="source", type=SearchFieldDataType.String, filterable=True),
        SearchField(name="content_vector", type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                    searchable=True, vector_search_dimensions=1536, vector_search_profile_name="vectors"),
    ],
    vector_search=VectorSearch(
        algorithms=[HnswAlgorithmConfiguration(name="hnsw")],
        profiles=[VectorSearchProfile(name="vectors", algorithm_configuration_name="hnsw", vectorizer_name="openai")],
        # The service embeds text queries itself, with its managed identity (role granted in main.bicep).
        vectorizers=[AzureOpenAIVectorizer(vectorizer_name="openai", parameters=AzureOpenAIVectorizerParameters(
            resource_url=env("OPENAI_ENDPOINT").rstrip("/"), deployment_name=EMBEDDING_MODEL, model_name=EMBEDDING_MODEL))],
    ),
    semantic_search=SemanticSearch(default_configuration_name="default", configurations=[SemanticConfiguration(
        name="default", prioritized_fields=SemanticPrioritizedFields(
            title_field=SemanticField(field_name="title"), content_fields=[SemanticField(field_name="content")]))]),
)
SearchIndexClient(env("SEARCH_ENDPOINT"), credential()).create_or_update_index(index)

docs = []
for path in sorted((SHARED / "docs").glob("*.md")):
    lines = path.read_text().strip().splitlines()
    body = " ".join(lines[1:]).strip()
    docs.append({"id": path.stem, "title": lines[0].lstrip("# "), "content": re.sub(r"\s+", " ", body),
                 "source": path.name})
vectors = openai_client().embeddings.create(model=EMBEDDING_MODEL, input=[d["content"] for d in docs]).data
for doc, item in zip(docs, vectors):
    doc["content_vector"] = item.embedding
results = SearchClient(env("SEARCH_ENDPOINT"), INDEX_NAME, credential()).upload_documents(docs)
print(f"index '{INDEX_NAME}': {sum(r.succeeded for r in results)}/{len(docs)} documents uploaded")
