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
Also, "Insufficient Evidence" is enforced at TWO points, not one:
1. If retrieval finds nothing above the similarity threshold at all -> rule-based
   Insufficient Evidence, the LLM is never called.
2. If evidence IS retrieved but the model itself judges that evidence doesn't
   actually address the dimension, the model must say so via an explicit
   "evidence_addresses_dimension": false field -> we override to Insufficient
   Evidence regardless of what risk_level the model guessed. This closes the
   gap where a model can retrieve tangentially-similar chunks (e.g. EU AI Act
   text about logging showing up for a "Privacy" query) and still confidently
   assign a risk level despite admitting the evidence doesn't cover the topic.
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
2. First decide: does the evidence actually address this specific dimension for this use case, \
or is it only tangentially related (e.g. it discusses a different governance topic entirely)? \
Be strict here — evidence about logging or oversight does NOT address "Privacy" just because \
it appears in the same regulation.
3. Always respond in valid JSON with exactly these fields:
   {"evidence_addresses_dimension": true | false, "risk_level": "Low" | "Medium" | "High", "reasoning": "<2-4 sentences, referencing the evidence>"}
4. If evidence_addresses_dimension is false, still provide your best-guess risk_level, but your \
reasoning MUST explain what is missing — the system will override your risk_level to
"Insufficient Evidence" automatically in that case, so be honest rather than stretching the evidence.
5. Keep reasoning grounded — reference what the evidence actually says, not general assumptions.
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
        evidence_addresses_dimension = parsed.get("evidence_addresses_dimension", True)

        if risk_level not in {"Low", "Medium", "High"}:
            raise ValueError(f"Model returned invalid risk_level: {risk_level!r}")

        # Rule-based override: the model does not get the final say on whether
        # weak/tangential evidence counts as grounding. If it admits the
        # evidence doesn't address the dimension, we force Insufficient
        # Evidence regardless of what risk_level it guessed.
        if not evidence_addresses_dimension:
            reasoning = (
                f"The model determined the retrieved evidence does not sufficiently address "
                f"'{dimension}' for this use case. Its underlying reasoning: {reasoning}"
            )
            risk_level = "Insufficient Evidence"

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
    verdicts_in_memory: List[DimensionVerdict] = []
    for dimension in GOVERNANCE_DIMENSIONS:
        result = _assess_single_dimension(db, use_case, dimension)
        verdict, model_used = result
        verdict.assessment_id = assessment.id
        db.add(verdict)
        models_used.add(model_used)
        verdicts_in_memory.append(verdict)

    assessment.model_used = ", ".join(sorted(models_used))
    # Built from the in-memory list, NOT a fresh DB query — the session is
    # configured with autoflush=False, so querying here before an explicit
    # flush/commit would silently return zero rows and produce an empty summary.
    assessment.overall_summary = _build_overall_summary(verdicts_in_memory)

    db.commit()
    db.refresh(assessment)
    return assessment


def _build_overall_summary(verdicts: List[DimensionVerdict]) -> str:
    """Deterministic (non-LLM) roll-up: count risk levels, no extra model call needed."""
    counts = {"High": 0, "Medium": 0, "Low": 0, "Insufficient Evidence": 0}
    for v in verdicts:
        counts[v.risk_level] = counts.get(v.risk_level, 0) + 1

    parts = [f"{v} {k}" for k, v in counts.items() if v > 0]
    return "Assessment complete: " + ", ".join(parts) + " across 10 governance dimensions."
