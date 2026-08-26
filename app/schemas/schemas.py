from pydantic import BaseModel, ConfigDict
from typing import List, Optional
from datetime import datetime


class UseCaseCreate(BaseModel):
    organization_id: int
    title: str
    description: str


class UseCaseOut(BaseModel):
    id: int
    organization_id: int
    title: str
    description: str
    submitted_at: datetime

    class Config:
        from_attributes = True


class CitationOut(BaseModel):
    chunk_id: int
    document_title: str
    authority_level: str
    section_reference: Optional[str]
    origin_url: Optional[str]
    publisher: Optional[str]
    publication_date: Optional[str]
    text: str


class DimensionVerdictOut(BaseModel):
    dimension: str
    risk_level: str
    reasoning: str
    confidence: Optional[float]
    citations: List[CitationOut]


class AssessmentOut(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    id: int
    use_case_id: int
    created_at: datetime
    model_used: str
    overall_summary: Optional[str]
    dimension_verdicts: List[DimensionVerdictOut]


class SourceIngestRequest(BaseModel):
    title: str
    authority_level: str  # "Law/Regulation" | "Regulatory Guidance" | "Industry Standard"
    raw_text: str
    origin_url: Optional[str] = None
    publisher: Optional[str] = None
    publication_date: Optional[str] = None


class OrganizationCreate(BaseModel):
    name: str
    industry: Optional[str] = None


class OrganizationOut(BaseModel):
    id: int
    name: str
    industry: Optional[str]

    class Config:
        from_attributes = True
