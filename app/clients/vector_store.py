"""
FAISS-backed vector store. Exposes a small, stable interface
(add / search / persist / load) so this could later be swapped for a
managed/distributed vector DB without touching retrieval or assessment logic.
"""
import json
import os
from typing import List, Tuple
import faiss
import numpy as np

from app.core.config import settings


class VectorStore:
    def __init__(self, dimension: int):
        self.dimension = dimension
        self.index_path = settings.faiss_index_path
        self.metadata_path = settings.faiss_metadata_path
        # Inner product on normalized vectors == cosine similarity
        self.index = faiss.IndexFlatIP(dimension)
        self.metadata = []  # parallel list: metadata[i] describes vector i (chunk_id, etc.)

        self._load_if_exists()

    def add(self, vectors: np.ndarray, metadatas: List[dict]) -> List[int]:
        """
        Adds vectors, returns their FAISS index positions.
        Each metadata dict is stamped with its own faiss_index_id so
        downstream consumers can resolve a search hit back to an exact,
        unambiguous source chunk (never just "some chunk of this document").
        """
        start_id = self.index.ntotal
        self.index.add(vectors)
        for offset, meta in enumerate(metadatas):
            meta["faiss_index_id"] = start_id + offset
        self.metadata.extend(metadatas)
        return list(range(start_id, start_id + len(metadatas)))

    def search(self, query_vector: np.ndarray, top_k: int) -> List[Tuple[dict, float]]:
        """Returns [(metadata, similarity_score), ...] sorted by relevance, best first."""
        if self.index.ntotal == 0:
            return []
        query_vector = query_vector.reshape(1, -1)
        scores, indices = self.index.search(query_vector, min(top_k, self.index.ntotal))
        results = []
        for idx, score in zip(indices[0], scores[0]):
            if idx == -1:
                continue
            results.append((self.metadata[idx], float(score)))
        return results

    def persist(self):
        os.makedirs(os.path.dirname(self.index_path), exist_ok=True)
        faiss.write_index(self.index, self.index_path)
        with open(self.metadata_path, "w") as f:
            json.dump(self.metadata, f)

    def _load_if_exists(self):
        if os.path.exists(self.index_path) and os.path.exists(self.metadata_path):
            self.index = faiss.read_index(self.index_path)
            with open(self.metadata_path, "r") as f:
                self.metadata = json.load(f)


_vector_store_instance = None


def get_vector_store() -> VectorStore:
    global _vector_store_instance
    if _vector_store_instance is None:
        from app.clients.embedding_client import get_embedding_client
        dim = get_embedding_client().dimension
        _vector_store_instance = VectorStore(dimension=dim)
    return _vector_store_instance
