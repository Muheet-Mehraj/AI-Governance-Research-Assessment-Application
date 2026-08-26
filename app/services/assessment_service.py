"""
Assessment service: the orchestration core of the application.

For a given use case, this runs the full pipeline for EVERY governance
dimension: retrieve evidence -> build a grounded prompt -> call the LLM ->
parse + validate structured output -> persist verdict + citations.

If retrieval finds no sufficiently relevant evidence for a dimension, the
LLM is never even asked to guess — the dimension is marked "Insufficient
Evidence" by rule, not by model judgment. This is the mechanism that
prevents confident-sounding hallucination from masquerading as grounded
governance analysis.
"""
import json
import logging
from typing import List
from sqlalchemy.orm import Session

from app.core.config import GOVERNANCE_DIMENSIONS
from app.models.db import UseCase, Assessment, DimensionVerdict
from app.services.retrieval_service import retrieve_for_dimension, RetrievedEvidence
from app.clients.llm_client import get_llm_client, AllModelsFailedError

logger = logging.getLogger("assessment_service")

VALID_RISK_LEVELS = {"Low", "Medium", "High", "Insufficient Evidence"}

SYSTEM_PROMPT = """You are an AI governance analyst. You assess a described AI use case \
against ONE specific governance dimension, using ONLY the evidence excerpts provided to you.

Rules you must follow strictly:
1. Base your assessment ONLY on the provided evidence excerpts. Do not use outside knowledge \
of regulations not shown to you.
2. If the evidence does not clearly address this dimension for this use case, say so honestly \
rather than inferring or guessing.
3. Always respond in valid JSON with exactly these fields:
   {"risk_level": "Low" | "Medium" | "High", "reasoning": "<2-4 sentences, referencing the evidence>"}
4. Keep reasoning grounded — reference what the evidence actually says, not general assumptions.
"""


def _build_user_prompt(dimension: str, use_case_description: str, evidence: List[RetrievedEvidence]) -> str:
    evidence_block = "\n\n".join(
        f"[Evidence {i+1} | Source: {e.document_title} ({e.authority_level})"
        f"{' | ' + e.section_reference if e.section_reference else ''}]\n{e.text}"
        for i, e in enumerate(evidence)
    )
    return f"""Governance Dimension: {dimension}

AI Use Case Description:
{use_case_description}

Relevant Evidence:
{evidence_block}

Assess this use case for the "{dimension}" dimension based strictly on the evidence above.
Respond only with the JSON object described in your instructions."""


def _assess_single_dimension(
    db: Session,
    use_case: UseCase,
    dimension: str,
) -> DimensionVerdict:
    evidence = retrieve_for_dimension(db, use_case.description, dimension)

    if not evidence:
        return DimensionVerdict(
            dimension=dimension,
            risk_level="Insufficient Evidence",
            reasoning=(
                f"No governance source in the knowledge base met the minimum relevance "
                f"threshold for '{dimension}' given this use case description. "
                f"Add relevant sources to the knowledge base to enable assessment of this dimension."
            ),
            citation_chunk_ids=[],
            confidence=0.0,
        )

    llm = get_llm_client()
    user_prompt = _build_user_prompt(dimension, use_case.description, evidence)

    try:
        raw_response, model_used = llm.generate(SYSTEM_PROMPT, user_prompt, json_mode=True)
        parsed = json.loads(raw_response)
        risk_level = parsed.get("risk_level", "").strip()
        reasoning = parsed.get("reasoning", "").strip()

        if risk_level not in {"Low", "Medium", "High"}:
            raise ValueError(f"Model returned invalid risk_level: {risk_level!r}")

    except (AllModelsFailedError, json.JSONDecodeError, ValueError) as e:
        logger.error(f"Assessment failed for dimension={dimension}: {e}")
        risk_level = "Insufficient Evidence"
        reasoning = (
            f"Automated assessment could not be completed for this dimension due to a "
            f"system error ({type(e).__name__}). Evidence was retrieved but not "
            f"successfully analyzed — manual review recommended."
        )
        model_used = "none (all models failed)"

    avg_similarity = sum(e.similarity for e in evidence) / len(evidence)

    return DimensionVerdict(
        dimension=dimension,
        risk_level=risk_level,
        reasoning=reasoning,
        citation_chunk_ids=[e.chunk_id for e in evidence],
        confidence=round(avg_similarity, 3),
    ), model_used


def run_assessment(db: Session, use_case_id: int) -> Assessment:
    """
    Runs a full assessment across all governance dimensions for a use case,
    persists the result, and returns the Assessment row (with dimension_verdicts
    loaded).
    """
    use_case = db.query(UseCase).filter(UseCase.id == use_case_id).first()
    if use_case is None:
        raise ValueError(f"UseCase {use_case_id} not found")

    assessment = Assessment(use_case_id=use_case.id, model_used="pending")
    db.add(assessment)
    db.flush()

    models_used = set()
    for dimension in GOVERNANCE_DIMENSIONS:
        result = _assess_single_dimension(db, use_case, dimension)
        verdict, model_used = result
        verdict.assessment_id = assessment.id
        db.add(verdict)
        models_used.add(model_used)

    assessment.model_used = ", ".join(sorted(models_used))
    assessment.overall_summary = _build_overall_summary(db, assessment.id)

    db.commit()
    db.refresh(assessment)
    return assessment


def _build_overall_summary(db: Session, assessment_id: int) -> str:
    """Deterministic (non-LLM) roll-up: count risk levels, no extra model call needed."""
    verdicts = db.query(DimensionVerdict).filter(DimensionVerdict.assessment_id == assessment_id).all()
    counts = {"High": 0, "Medium": 0, "Low": 0, "Insufficient Evidence": 0}
    for v in verdicts:
        counts[v.risk_level] = counts.get(v.risk_level, 0) + 1

    parts = [f"{v} {k}" for k, v in counts.items() if v > 0]
    return "Assessment complete: " + ", ".join(parts) + " across governance dimensions."
