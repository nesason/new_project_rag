import os

from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from dotenv import load_dotenv

load_dotenv()

search = SearchClient(
    endpoint=os.environ["AZURE_SEARCH_ENDPOINT"],
    index_name=os.environ["AZURE_SEARCH_INDEX"],
    credential=AzureKeyCredential(os.environ["AZURE_SEARCH_KEY"]),
)

counts = {}
for r in search.search(search_text="*", select=["doc_id", "source"], top=1000):
    key = (r["doc_id"][:8], r["source"])
    counts[key] = counts.get(key, 0) + 1

print("total:", sum(counts.values()))
for (doc, source), n in counts.items():
    print(f"{doc}  {n} chunks  {source}")