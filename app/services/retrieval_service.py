"""
Retrieval service: given a use case description and a governance dimension
(e.g. "Bias/Fairness"), finds the most relevant source chunks.

Retrieval is dimension-aware — we bias the query by combining the use case
text with the dimension name, since "how does this use case handle bias?"
should surface different evidence than "how does it handle security?".
"""
from typing import List
from dataclasses import dataclass
from sqlalchemy.orm import Session

from app.core.config import settings
from app.clients.embedding_client import get_embedding_client
from app.clients.vector_store import get_vector_store
from app.models.db import SourceChunk


@dataclass
class RetrievedEvidence:
    chunk_id: int
    text: str
    document_title: str
    authority_level: str
    section_reference: str | None
    similarity: float


def retrieve_for_dimension(
    db: Session,
    use_case_description: str,
    dimension: str,
    top_k: int = None,
) -> List[RetrievedEvidence]:
    """
    Returns evidence chunks relevant to this use case for this specific
    governance dimension, filtered by a minimum similarity threshold so
    weak/irrelevant matches don't get passed to the LLM as if they were
    solid grounding.
    """
    top_k = top_k or settings.top_k_per_dimension
    query = f"{dimension} considerations for the following AI system: {use_case_description}"

    embedder = get_embedding_client()
    query_vector = embedder.embed_one(query)

    store = get_vector_store()
    raw_results = store.search(query_vector, top_k=top_k)

    evidence = []
    for rank, (metadata, score) in enumerate(raw_results):
        if score < settings.min_similarity_score:
            continue
        # Resolve back to the exact chunk via its unique FAISS index id —
        # never by document_id alone, since a document has many chunks.
        faiss_id = metadata.get("faiss_index_id")
        chunk_row = (
            db.query(SourceChunk)
            .filter(SourceChunk.faiss_index_id == faiss_id)
            .first()
        )
        if chunk_row is None:
            continue
        evidence.append(RetrievedEvidence(
            chunk_id=chunk_row.id,
            text=chunk_row.text,
            document_title=metadata["document_title"],
            authority_level=metadata["authority_level"],
            section_reference=chunk_row.section_reference,
            similarity=score,
        ))

    return evidence
