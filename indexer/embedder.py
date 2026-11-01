import os

from dotenv import load_dotenv

load_dotenv()

from clients import get_blob_service, get_openai_client

client = get_openai_client()
DEPLOYMENT = os.environ["AZURE_OPENAI_EMBEDDING_DEPLOYMENT"]


def embed_texts(texts, batch_size=16):
    """Return one vector per text, sending requests in batches."""
    vectors = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        response = client.embeddings.create(model=DEPLOYMENT, input=batch)
        vectors.extend(item.embedding for item in response.data)
    return vectors


if __name__ == "__main__":
    from chunker import chunk_pdf

    service = get_blob_service()
    container = service.get_container_client(os.environ["BLOB_CONTAINER"])

    for blob in container.list_blobs():
        data = container.download_blob(blob.name).readall()
        chunks = chunk_pdf(blob.name, data)
        vectors = embed_texts([c["text"] for c in chunks])
        print(f"{len(chunks)} chunks -> {len(vectors)} vectors")
        print(f"vector length: {len(vectors[0])}")
        print(f"first 5 numbers: {vectors[0][:5]}")