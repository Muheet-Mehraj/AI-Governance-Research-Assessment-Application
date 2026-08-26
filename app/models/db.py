"""
SQLAlchemy models — the persistent, structured data layer.

Design principle: use cases, assessments, dimension verdicts, sources, and
citations are all ROWS, not code. Adding a new governance dimension or a
new use case never requires touching this file's logic, only inserting data.
"""
from datetime import datetime
from sqlalchemy import (
    create_engine, Column, Integer, String, Text, Float, DateTime,
    ForeignKey, JSON
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

from app.core.config import settings

Base = declarative_base()


class Organization(Base):
    """Tenant boundary — every use case and source belongs to an org."""
    __tablename__ = "organizations"

    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    industry = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    use_cases = relationship("UseCase", back_populates="organization")


class SourceDocument(Base):
    """
    A governance source (e.g. EU AI Act excerpt, NIST AI RMF section).
    Ingested once, chunked, and embedded into FAISS. The authority_level
    field is what lets the system distinguish Law vs Guidance vs Standard.
    """
    __tablename__ = "source_documents"

    id = Column(Integer, primary_key=True)
    title = Column(String, nullable=False)
    authority_level = Column(String, nullable=False)  # Law/Regulation | Regulatory Guidance | Industry Standard
    publisher = Column(String, nullable=True)
    publication_date = Column(String, nullable=True)
    origin_url = Column(String, nullable=True)
    ingested_at = Column(DateTime, default=datetime.utcnow)
    version_tag = Column(String, default="v1")  # bump when source text is updated

    chunks = relationship("SourceChunk", back_populates="document")


class SourceChunk(Base):
    """
    A single embedded chunk of a source document. faiss_index_id links this
    row to its vector position in the FAISS index, so retrieval results can
    be resolved back to real, inspectable, cited text.
    """
    __tablename__ = "source_chunks"

    id = Column(Integer, primary_key=True)
    document_id = Column(Integer, ForeignKey("source_documents.id"), nullable=False)
    faiss_index_id = Column(Integer, nullable=False, unique=True)
    text = Column(Text, nullable=False)
    section_reference = Column(String, nullable=True)  # e.g. "Article 9(2)"

    document = relationship("SourceDocument", back_populates="chunks")


class UseCase(Base):
    """A submitted AI use case awaiting or having received assessment."""
    __tablename__ = "use_cases"

    id = Column(Integer, primary_key=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=False)
    submitted_at = Column(DateTime, default=datetime.utcnow)

    organization = relationship("Organization", back_populates="use_cases")
    assessments = relationship("Assessment", back_populates="use_case")


class Assessment(Base):
    """
    One full assessment run over a use case. Kept versioned/timestamped so
    re-assessing a use case (e.g. after the knowledge base updates) doesn't
    destroy the audit trail of prior assessments.
    """
    __tablename__ = "assessments"

    id = Column(Integer, primary_key=True)
    use_case_id = Column(Integer, ForeignKey("use_cases.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    model_used = Column(String, nullable=False)  # which Groq model actually answered
    overall_summary = Column(Text, nullable=True)

    use_case = relationship("UseCase", back_populates="assessments")
    dimension_verdicts = relationship("DimensionVerdict", back_populates="assessment")


class DimensionVerdict(Base):
    """
    The per-dimension result (Data, Privacy, Bias/Fairness, ...) for one
    assessment. Stores the reasoning text AND the exact citations it was
    grounded in, so "why did the system conclude this?" always has an
    answer traceable to real source text.
    """
    __tablename__ = "dimension_verdicts"

    id = Column(Integer, primary_key=True)
    assessment_id = Column(Integer, ForeignKey("assessments.id"), nullable=False)
    dimension = Column(String, nullable=False)
    risk_level = Column(String, nullable=False)  # Low | Medium | High | Insufficient Evidence
    reasoning = Column(Text, nullable=False)
    citation_chunk_ids = Column(JSON, nullable=True)  # list[int] -> SourceChunk.id
    confidence = Column(Float, nullable=True)  # derived from retrieval similarity, not the LLM's self-report

    assessment = relationship("Assessment", back_populates="dimension_verdicts")


# --- Engine / session setup ---
engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False} if "sqlite" in settings.database_url else {}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db():
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
