"""The embedding model, used by ingest.py (chunks) and retrieve.py (questions).

Chunks and questions MUST go through the same model; questions also get the query instruction.
"""
from functools import lru_cache

import numpy as np
from sentence_transformers import SentenceTransformer

from config import settings


@lru_cache(maxsize=1)  # load the model once per process (takes a few seconds), then reuse it
def get_model() -> SentenceTransformer:
    model = SentenceTransformer(settings.embedding_model, model_kwargs={"dtype": "auto"})
    model.max_seq_length = 1024  # our chunks are <= ~1500 characters (~400 tokens); caps GPU memory
    dims = model.get_embedding_dimension()
    if dims != settings.embedding_dims:
        raise SystemExit(f"{settings.embedding_model} makes {dims}-dim vectors, config says {settings.embedding_dims}")
    print(f"Embedding model {settings.embedding_model} on {model.device}")
    return model


def embed_documents(texts: list[str], batch_size: int = 16) -> np.ndarray:
    """Chunks: no instruction. Returns one row of `embedding_dims` numbers per text."""
    return get_model().encode(
        texts,
        batch_size=batch_size,         # texts per step on the GPU; lower it if you run out of memory
        normalize_embeddings=True,     # length 1, so cosine similarity = dot product
        show_progress_bar=len(texts) > batch_size,
    )


def embed_query(question: str) -> np.ndarray:
    """A user question: WITH the query instruction the model was trained with."""
    return get_model().encode(
        question,
        prompt_name=settings.embedding_query_prompt,
        normalize_embeddings=True,
    )


if __name__ == "__main__":  # quick check: python embed.py
    q = embed_query("How do I register my address in The Hague?")
    d = embed_documents(["Register at the municipality within 5 days of moving to The Hague.",
                         "Bake the cake for 30 minutes."])
    print("vector length:", q.shape[0], "| similarity to registration / cake:", (d @ q).round(3))
