"""
Ingestion service: takes raw governance source text, chunks it into
semantically coherent pieces, embeds each chunk, stores it in FAISS,
and persists structured metadata in the relational DB.

This pipeline is generic over content — the same code ingests an EU AI Act
excerpt, a NIST AI RMF section, or a customer's internal policy document.
Adding a new source is a data operation (call ingest_document), never a
code change.
"""
import re
from typing import List
from sqlalchemy.orm import Session

from app.models.db import SourceDocument, SourceChunk
from app.clients.embedding_client import get_embedding_client
from app.clients.vector_store import get_vector_store
from app.core.config import SOURCE_AUTHORITY_LEVELS


def chunk_text(text: str, max_chunk_chars: int = 800, overlap_chars: int = 100) -> List[str]:
    """
    Simple paragraph-aware chunking: split on double newlines first (natural
    section boundaries), then merge/split to stay near max_chunk_chars with
    a small overlap so context isn't severed mid-idea.
    """
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks = []
    current = ""

    for para in paragraphs:
        if len(current) + len(para) <= max_chunk_chars:
            current = f"{current}\n\n{para}".strip()
        else:
            if current:
                chunks.append(current)
            # start new chunk, carrying a small overlap from the end of the previous one
            overlap = current[-overlap_chars:] if current else ""
            current = f"{overlap}\n\n{para}".strip()

    if current:
        chunks.append(current)

    return chunks


def ingest_document(
    db: Session,
    title: str,
    authority_level: str,
    raw_text: str,
    origin_url: str = None,
    publisher: str = None,
    publication_date: str = None,
    section_prefix: str = "",
) -> SourceDocument:
    """
    Ingests one document: creates the DB record, chunks the text, embeds
    every chunk, adds vectors to FAISS, and persists chunk rows linking
    back to their FAISS index position for later citation resolution.

    Raises ValueError if authority_level isn't one of the recognized tiers —
    this keeps the Law/Guidance/Standard/Research/Vendor/General-Web
    distinction meaningful rather than allowing arbitrary free-text labels
    to silently dilute it.
    """
    if authority_level not in SOURCE_AUTHORITY_LEVELS:
        raise ValueError(
            f"Unknown authority_level '{authority_level}'. "
            f"Must be one of: {SOURCE_AUTHORITY_LEVELS}"
        )

    doc = SourceDocument(
        title=title,
        authority_level=authority_level,
        origin_url=origin_url,
        publisher=publisher,
        publication_date=publication_date,
    )
    db.add(doc)
    db.flush()  # get doc.id without committing yet

    chunks = chunk_text(raw_text)
    if not chunks:
        db.commit()
        return doc

    embedder = get_embedding_client()
    vectors = embedder.embed(chunks)

    store = get_vector_store()
    metadatas = [
        {"document_id": doc.id, "document_title": title, "authority_level": authority_level}
        for _ in chunks
    ]
    faiss_ids = store.add(vectors, metadatas)
    store.persist()

    for i, (chunk_text_val, faiss_id) in enumerate(zip(chunks, faiss_ids)):
        db.add(SourceChunk(
            document_id=doc.id,
            faiss_index_id=faiss_id,
            text=chunk_text_val,
            section_reference=f"{section_prefix} #{i+1}" if section_prefix else None,
        ))

    db.commit()
    db.refresh(doc)
    return doc
