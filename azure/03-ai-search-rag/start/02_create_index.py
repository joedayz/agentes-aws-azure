"""Create the search index: text fields, a vector field (HNSW) and a semantic configuration."""
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (AzureOpenAIVectorizer, AzureOpenAIVectorizerParameters,
                                                   HnswAlgorithmConfiguration, SearchableField, SearchField,
                                                   SearchFieldDataType, SearchIndex, SemanticConfiguration,
                                                   SemanticField, SemanticPrioritizedFields, SemanticSearch,
                                                   SimpleField, VectorSearch, VectorSearchProfile)

from config import EMBEDDING_DEPLOYMENT, EMBEDDING_DIMENSIONS, ENDPOINT, INDEX_NAME, get_credential, require_search

index_client = SearchIndexClient(require_search(), get_credential())

# TODO: define the fields id, title, content, category, url and content_vector (Collection(Single), 1536 dims, vector_search_profile_name="vector-profile")
raise NotImplementedError

# TODO: configure vector search with an HNSW algorithm and a profile that uses it, and a semantic configuration on title and content
raise NotImplementedError

index = SearchIndex(name=INDEX_NAME, fields=fields, vector_search=vector_search, semantic_search=semantic_search)
index_client.create_or_update_index(index)
print(f"index '{INDEX_NAME}' ready with {len(fields)} fields")
