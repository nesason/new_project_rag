import os

from azure.storage.blob import BlobServiceClient, CorsRule
from dotenv import load_dotenv

load_dotenv()
svc = BlobServiceClient.from_connection_string(os.environ["AZURE_STORAGE_CONNECTION_STRING"])
rule = CorsRule(
    allowed_origins=["http://127.0.0.1:8000", "http://localhost:8000"],
    allowed_methods=["PUT", "OPTIONS"],
    allowed_headers=["*"],
    exposed_headers=["*"],
    max_age_in_seconds=3600,
)
svc.set_service_properties(cors=[rule])
print("CORS set")