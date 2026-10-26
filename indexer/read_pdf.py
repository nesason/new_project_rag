import io
import os

from azure.storage.blob import BlobServiceClient
from dotenv import load_dotenv
from pypdf import PdfReader

load_dotenv()

connection_string = os.environ["AZURE_STORAGE_CONNECTION_STRING"]
container = os.environ["BLOB_CONTAINER"]

service = BlobServiceClient.from_connection_string(connection_string)
container_client = service.get_container_client(container)

found = False
for blob in container_client.list_blobs():
    found = True
    print(f"Found: {blob.name} ({blob.size} bytes)")
    data = container_client.download_blob(blob.name).readall()
    reader = PdfReader(io.BytesIO(data))
    print(f"Pages: {len(reader.pages)}")
    first_page_text = reader.pages[0].extract_text() or ""
    print(first_page_text[:500])
    print("-" * 40)

if not found:
    print("Connected, but the container is empty.")