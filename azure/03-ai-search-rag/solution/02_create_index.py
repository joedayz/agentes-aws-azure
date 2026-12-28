"""Create the search index: text fields, a vector field (HNSW) and a semantic configuration."""
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (AzureOpenAIVectorizer, AzureOpenAIVectorizerParameters,
                                                   HnswAlgorithmConfiguration, SearchableField, SearchField,
                                                   SearchFieldDataType, SearchIndex, SemanticConfiguration,
                                                   SemanticField, SemanticPrioritizedFields, SemanticSearch,
                                                   SimpleField, VectorSearch, VectorSearchProfile)

from config import EMBEDDING_DEPLOYMENT, EMBEDDING_DIMENSIONS, ENDPOINT, INDEX_NAME, get_credential, require_search

index_client = SearchIndexClient(require_search(), get_credential())

# >>> SOLUTION: define the fields id, title, content, category, url and content_vector (Collection(Single), 1536 dims, vector_search_profile_name="vector-profile")
fields = [
    SimpleField(name="id", type=SearchFieldDataType.String, key=True),
    SearchableField(name="title", type=SearchFieldDataType.String),
    SearchableField(name="content", type=SearchFieldDataType.String),
    SimpleField(name="category", type=SearchFieldDataType.String, filterable=True, facetable=True),
    SimpleField(name="url", type=SearchFieldDataType.String),  # lets agents cite a source link (lesson 04)
    SearchField(
        name="content_vector",
        type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
        searchable=True,
        vector_search_dimensions=EMBEDDING_DIMENSIONS,
        vector_search_profile_name="vector-profile",
    ),
]
# <<< SOLUTION

# >>> SOLUTION: configure vector search with an HNSW algorithm and a profile that uses it, and a semantic configuration on title and content
vector_search = VectorSearch(
    algorithms=[HnswAlgorithmConfiguration(name="hnsw")],
    profiles=[VectorSearchProfile(name="vector-profile", algorithm_configuration_name="hnsw",
                                  vectorizer_name="openai-vectorizer")],
    # Lets the service embed a text query by itself (needed by the agent tool in lesson 04).
    # It calls the embeddings deployment with the search service managed identity.
    vectorizers=[AzureOpenAIVectorizer(
        vectorizer_name="openai-vectorizer",
        parameters=AzureOpenAIVectorizerParameters(
            resource_url=ENDPOINT.rstrip("/"),
            deployment_name=EMBEDDING_DEPLOYMENT,
            model_name=EMBEDDING_DEPLOYMENT,
        ),
    )],
)
semantic_search = SemanticSearch(
    default_configuration_name="semantic-config",
    configurations=[SemanticConfiguration(
        name="semantic-config",
        prioritized_fields=SemanticPrioritizedFields(
            title_field=SemanticField(field_name="title"),
            content_fields=[SemanticField(field_name="content")],
        ),
    )],
)
# <<< SOLUTION

index = SearchIndex(name=INDEX_NAME, fields=fields, vector_search=vector_search, semantic_search=semantic_search)
index_client.create_or_update_index(index)
print(f"index '{INDEX_NAME}' ready with {len(fields)} fields")
