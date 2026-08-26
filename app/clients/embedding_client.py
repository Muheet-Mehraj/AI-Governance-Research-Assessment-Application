"""
Embedding client — wraps sentence-transformers so the rest of the app
depends on this interface, not on a specific embedding library. Swapping
to a hosted embedding API later means changing only this file.
"""
from functools import lru_cache
from typing import List
import numpy as np
from sentence_transformers import SentenceTransformer

from app.core.config import settings


class EmbeddingClient:
    def __init__(self, model_name: str = None):
        self.model_name = model_name or settings.embedding_model
        self._model = SentenceTransformer(self.model_name)

    def embed(self, texts: List[str]) -> np.ndarray:
        """Returns a (len(texts), dim) float32 array, L2-normalized for cosine similarity via inner product."""
        vectors = self._model.encode(texts, convert_to_numpy=True, show_progress_bar=False)
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        norms[norms == 0] = 1e-8
        return (vectors / norms).astype("float32")

    def embed_one(self, text: str) -> np.ndarray:
        return self.embed([text])[0]

    @property
    def dimension(self) -> int:
        return self._model.get_sentence_embedding_dimension()


@lru_cache(maxsize=1)
def get_embedding_client() -> EmbeddingClient:
    """Singleton — loading the model is expensive, do it once per process."""
    return EmbeddingClient()
