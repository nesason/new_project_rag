import os

from azure.core.credentials import AzureKeyCredential
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    HnswAlgorithmConfiguration,
    SearchableField,
    SearchField,
    SearchFieldDataType,
    SearchIndex,
    SimpleField,
    VectorSearch,
    VectorSearchProfile,
)
from dotenv import load_dotenv

load_dotenv()

DIMENSIONS = int(os.environ.get("EMBEDDING_DIMENSIONS") or 1536)

client = SearchIndexClient(
    endpoint=os.environ["AZURE_SEARCH_ENDPOINT"],
    credential=AzureKeyCredential(os.environ["AZURE_SEARCH_KEY"]),
)

fields = [
    SimpleField(name="id", type=SearchFieldDataType.String, key=True),
    SimpleField(name="doc_id", type=SearchFieldDataType.String, filterable=True),
    SearchableField(name="source", type=SearchFieldDataType.String, filterable=True),
    SimpleField(name="page", type=SearchFieldDataType.Int32, filterable=True),
    SimpleField(name="chunk_index", type=SearchFieldDataType.Int32),
    SimpleField(name="content_hash", type=SearchFieldDataType.String, filterable=True),
    SearchableField(name="text", type=SearchFieldDataType.String),
    SearchField(
        name="embedding",
        type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
        searchable=True,
        vector_search_dimensions=DIMENSIONS,
        vector_search_profile_name="vec-profile",
    ),
]

vector_search = VectorSearch(
    algorithms=[HnswAlgorithmConfiguration(name="hnsw")],
    profiles=[VectorSearchProfile(name="vec-profile", algorithm_configuration_name="hnsw")],
)

index = SearchIndex(
    name=os.environ["AZURE_SEARCH_INDEX"],
    fields=fields,
    vector_search=vector_search,
)

client.create_or_update_index(index)
print(f"index ready: {index.name} ({DIMENSIONS} dimensions)")