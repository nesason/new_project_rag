import os

from azure.core.credentials import AzureKeyCredential
from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from azure.search.documents import SearchClient
from azure.storage.blob import BlobServiceClient
from openai import AzureOpenAI

_credential = None


def _cred():
    global _credential
    if _credential is None:
        _credential = DefaultAzureCredential()
    return _credential


def get_search_client(index_name=None):
    key = os.environ.get("AZURE_SEARCH_KEY")
    return SearchClient(
        endpoint=os.environ["AZURE_SEARCH_ENDPOINT"],
        index_name=index_name or os.environ["AZURE_SEARCH_INDEX"],
        credential=AzureKeyCredential(key) if key else _cred(),
    )


def get_openai_client():
    kwargs = {
        "azure_endpoint": os.environ["AZURE_OPENAI_ENDPOINT"],
        "api_version": "2024-06-01",
    }
    key = os.environ.get("AZURE_OPENAI_KEY")
    if key:
        kwargs["api_key"] = key
    else:
        kwargs["azure_ad_token_provider"] = get_bearer_token_provider(
            _cred(), "https://cognitiveservices.azure.com/.default"
        )
    return AzureOpenAI(**kwargs)


def get_blob_service():
    conn = os.environ.get("AZURE_STORAGE_CONNECTION_STRING")
    if conn:
        return BlobServiceClient.from_connection_string(conn)
    account = os.environ["STORAGE_ACCOUNT_NAME"]
    return BlobServiceClient(
        account_url=f"https://{account}.blob.core.windows.net",
        credential=_cred(),
    )