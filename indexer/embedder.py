import os

from dotenv import load_dotenv

load_dotenv()

from clients import get_openai_client

client = get_openai_client()
DEPLOYMENT = os.environ["AZURE_OPENAI_EMBEDDING_DEPLOYMENT"]
# Optional: shorter vectors (text-embedding-3 models). Unset = model default.
DIMENSIONS = int(os.environ["EMBEDDING_DIMENSIONS"]) if os.environ.get("EMBEDDING_DIMENSIONS") else None


def embed_texts(texts, batch_size=16, dimensions=DIMENSIONS):
    """Return one vector per text, sending requests in batches."""
    extra = {"dimensions": dimensions} if dimensions else {}
    vectors = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        response = client.embeddings.create(model=DEPLOYMENT, input=batch, **extra)
        vectors.extend(item.embedding for item in response.data)
    return vectors


if __name__ == "__main__":
    vectors = embed_texts(["בדיקה קצרה של מודל ההטמעה"])
    print("dimensions requested:", DIMENSIONS)
    print("vector length:", len(vectors[0]))