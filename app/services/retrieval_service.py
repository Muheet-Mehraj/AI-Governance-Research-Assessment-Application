"""
Retrieval service: executes dimension-aware retrieval and authority-weighted
re-ranking across the 6-tier AI governance source taxonomy.
"""
from typing import List, Dict, Optional
from dataclasses import dataclass
from sqlalchemy.orm import Session

from app.core.config import settings
from app.clients.embedding_client import get_embedding_client
from app.clients.vector_store import get_vector_store
from app.models.db import SourceChunk

# Mandatory 6-tier Source Taxonomy & Authority Weighting
SOURCE_TAXONOMY_WEIGHTS: Dict[str, float] = {
    "Law/Regulation": 1.00,        # Fixed: removed spaces around the slash
    "Regulatory Guidance": 0.85,   # e.g., NIST AI RMF 1.0, EDPB Guidelines
    "Industry Standard": 0.70,     # e.g., ISO/IEC 42001, IEEE 7000
    "Research": 0.55,              # e.g., Stanford HAI, peer-reviewed literature
    "Vendor Information": 0.40,    # e.g., OpenAI System Cards, Model Cards
    "General Web Content": 0.20,   # e.g., Industry blogs, commentary
}

# Dimension-specific governance keywords to focus semantic retrieval
DIMENSION_KEYWORD_MAP: Dict[str, str] = {
    "Data": "data quality, lineage, training datasets, representativeness, data governance ISO 42001",
    "Privacy": "data protection, GDPR, PII minimization, consent, privacy-preserving machine learning",
    "Bias/Fairness": "algorithmic bias, demographic parity, fairness metrics, disparate impact, non-discrimination",
    "Human Oversight": "human-in-the-loop, HITL, human agency, EU AI Act Article 14, manual override, escalation",
    "Explainability": "model interpretability, XAI, post-hoc explanations, decision transparency, feature attribution",
    "Security": "adversarial robustness, data poisoning, prompt injection, model extraction, vulnerability management",
    "Decision Impact": "consequential decisions, high-risk AI classification, fundamental rights impact, societal harm",
    "Regulatory Exposure": "statutory compliance, regulatory penalties, EU AI Act Annex III, enforcement risk",
    "Model Risk": "model validation, performance degradation, drift, failure modes, accuracy thresholds",
    "Monitoring": "continuous monitoring, telemetry, audit logging, post-market surveillance, feedback loops",
}


@dataclass
class RetrievedEvidence:
    chunk_id: int
    text: str
    document_title: str
    authority_level: str
    authority_weight: float
    section_reference: Optional[str]
    raw_similarity: float
    composite_score: float


def retrieve_for_dimension(
    db: Session,
    use_case_description: str,
    dimension: str,
    top_k: int = None,
) -> List[RetrievedEvidence]:
    """
    Retrieves evidence chunks relevant to the use case and dimension,
    re-ranking by combining semantic similarity (70%) and source authority tier (30%).
    """
    top_k = top_k or settings.top_k_per_dimension
    keywords = DIMENSION_KEYWORD_MAP.get(dimension, "")
    query = (
        f"Governance requirement for {dimension} in AI system. "
        f"Key concepts: {keywords}. "
        f"Use case context: {use_case_description}"
    )

    embedder = get_embedding_client()
    query_vector = embedder.embed_one(query)

    store = get_vector_store()
    # Fetch a wider candidate pool for authority-weighted re-ranking
    raw_results = store.search(query_vector, top_k=top_k * 3)

    candidates: List[RetrievedEvidence] = []
    for metadata, score in raw_results:
        if score < settings.min_similarity_score:
            continue

        faiss_id = metadata.get("faiss_index_id")
        chunk_row = (
            db.query(SourceChunk)
            .filter(SourceChunk.faiss_index_id == faiss_id)
            .first()
        )
        if chunk_row is None:
            continue

        authority = metadata.get("authority_level", "General Web Content")
        auth_weight = SOURCE_TAXONOMY_WEIGHTS.get(authority, 0.20)
        
        # Composite score blends semantic match with source hierarchy
        composite_score = round((0.70 * score) + (0.30 * auth_weight), 4)

        candidates.append(
            RetrievedEvidence(
                chunk_id=chunk_row.id,
                text=chunk_row.text,
                document_title=metadata.get("document_title", "Unknown Source"),
                authority_level=authority,
                authority_weight=auth_weight,
                section_reference=chunk_row.section_reference,
                raw_similarity=round(score, 3),
                composite_score=composite_score,
            )
        )

    # Sort descending by composite authority-similarity score and truncate to top_k
    candidates.sort(key=lambda x: x.composite_score, reverse=True)
    return candidates[:top_k]