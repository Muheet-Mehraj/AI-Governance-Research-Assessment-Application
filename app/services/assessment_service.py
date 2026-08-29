"""
Assessment service: orchestrates criteria-driven, repeatable governance
evaluations across all 10 dimensions using verified public research sources.
"""
import json
import logging
from typing import List, Dict, Any, Tuple
from sqlalchemy.orm import Session

from app.core.config import GOVERNANCE_DIMENSIONS
from app.models.db import UseCase, Assessment, DimensionVerdict
from app.services.retrieval_service import retrieve_for_dimension, RetrievedEvidence
from app.clients.llm_client import get_llm_client, AllModelsFailedError

logger = logging.getLogger("assessment_service")

# Standardized Dimension Evaluation Rubrics
DIMENSION_RUBRICS: Dict[str, str] = {
    "Data": "Evaluate training data lineage, data quality controls, representative sampling, and protection against poisoned/unverified training data.",
    "Privacy": "Evaluate personal data minimization, lawful processing basis (GDPR Art. 6/9), user consent flows, PII storage safeguards, and re-identification risks.",
    "Bias/Fairness": "Evaluate testing for disparate impact, demographic representation across protected classes, fairness metrics, and anti-discrimination mitigations.",
    "Human Oversight": "Evaluate human-in-the-loop (HITL) or human-on-the-loop (HOTL) controls, operator override ability, escalation paths, and decision veto power (EU AI Act Art. 14).",
    "Explainability": "Evaluate technical interpretability, user-facing rationale generation, post-hoc explanations, and transparency regarding algorithmic logic.",
    "Security": "Evaluate resilience against adversarial attacks, prompt injection, data poisoning, model theft, API security, and access control policies.",
    "Decision Impact": "Evaluate severity and reversibility of automated decisions on end-users' legal status, financial wellbeing, physical health, or fundamental rights.",
    "Regulatory Exposure": "Evaluate statutory classification (e.g. EU AI Act Prohibited vs High-Risk Annex III), mandatory compliance obligations, and non-compliance liability.",
    "Model Risk": "Evaluate baseline validation protocols, model drift detection, hallucinations/error handling, and fallback operational modes.",
    "Monitoring": "Evaluate continuous operational logging, telemetry auditing, feedback mechanisms, incident reporting, and post-deployment oversight.",
}

SYSTEM_PROMPT = """You are an Enterprise AI Governance and Regulatory Auditor. \
Your role is to execute a rigorous, deterministic, evidence-grounded assessment of an AI use case.

You must follow these rules strictly:
1. Ground your analysis ONLY on the provided evidence excerpts. Cite specific provisions and standards.
2. Structure your assessment against the provided Governance Evaluation Rubric.
3. Classify risk level strictly:
   - High: The use case has significant gaps, affects fundamental rights, involves high-risk statutory exposure, or lacks mandatory safeguards required by cited regulations/standards.
   - Medium: Moderate risk with partial controls, non-critical decision impact, or reliance on voluntary guidance.
   - Low: Low decision impact, low regulatory scrutiny, or comprehensive evidence-backed safeguards.
4. If the retrieved evidence does not directly address the specific dimension for this use case, set "evidence_addresses_dimension": false.
5. Return ONLY a valid JSON object matching this schema:
{
    "evidence_addresses_dimension": true,
    "risk_level": "Low" | "Medium" | "High",
    "evaluated_criteria": "<Summary of criteria analyzed from the rubric>",
    "identified_gaps": "<Explicit gaps between use case implementation and evidence requirements>",
    "reasoning": "<2-4 grounded sentences citing specific source names, sections, and authority levels>"
}"""


def _build_user_prompt(dimension: str, use_case_description: str, evidence: List[RetrievedEvidence]) -> str:
    rubric = DIMENSION_RUBRICS.get(dimension, "Evaluate general responsible AI governance criteria.")
    evidence_block = "\n\n".join(
        f"[Evidence {i+1} | Source: {e.document_title} | Tier: {e.authority_level}"
        f"{' | Ref: ' + e.section_reference if e.section_reference else ''}]\n{e.text}"
        for i, e in enumerate(evidence)
    )
    return f"""Governance Dimension: {dimension}
Evaluation Rubric: {rubric}

AI Use Case Description:
{use_case_description}

Retrieved Governance Evidence (Ranked by Authority & Relevance):
{evidence_block}

Execute the assessment for "{dimension}" strictly using the rubric and evidence above.
Respond only with the requested JSON object."""


def _assess_single_dimension(
    db: Session,
    use_case: UseCase,
    dimension: str,
) -> Tuple[DimensionVerdict, str]:
    evidence = retrieve_for_dimension(db, use_case.description, dimension)

    if not evidence:
        return DimensionVerdict(
            dimension=dimension,
            risk_level="Insufficient Evidence",
            reasoning=(
                f"No authoritative governance sources met the minimum relevance threshold for "
                f"'{dimension}'. Automated assessment skipped to prevent ungrounded hallucination."
            ),
            citation_chunk_ids=[],
            confidence=0.0,
        ), "Rule Engine (Pre-LLM Filter)"

    llm = get_llm_client()
    user_prompt = _build_user_prompt(dimension, use_case.description, evidence)

    try:
        raw_response, model_used = llm.generate(SYSTEM_PROMPT, user_prompt, json_mode=True)
        parsed = json.loads(raw_response)
        
        evidence_addresses = parsed.get("evidence_addresses_dimension", True)
        risk_level = parsed.get("risk_level", "").strip()
        reasoning = parsed.get("reasoning", "").strip()
        gaps = parsed.get("identified_gaps", "").strip()

        if risk_level not in {"Low", "Medium", "High"}:
            raise ValueError(f"Invalid risk_level returned: {risk_level!r}")

        # Deterministic Guardrail: Override if LLM admits evidence is irrelevant
        if not evidence_addresses:
            risk_level = "Insufficient Evidence"
            reasoning = (
                f"The model determined the retrieved evidence does not sufficiently address "
                f"'{dimension}' for this specific context. Missing factors: {gaps or reasoning}"
            )
        elif gaps:
            reasoning = f"{reasoning} [Identified Gaps: {gaps}]"

    except (AllModelsFailedError, json.JSONDecodeError, ValueError) as e:
        logger.error(f"Assessment error for dimension={dimension}: {e}")
        risk_level = "Insufficient Evidence"
        reasoning = f"Assessment failed due to processing error ({type(e).__name__}). Manual review required."
        model_used = "Fallback Guardrail"

    # Authority-weighted confidence metric: (Avg Sim * 0.6) + (Avg Authority Weight * 0.4)
    avg_sim = sum(e.raw_similarity for e in evidence) / len(evidence)
    avg_auth = sum(e.authority_weight for e in evidence) / len(evidence)
    confidence = round((avg_sim * 0.60) + (avg_auth * 0.40), 3)

    verdict = DimensionVerdict(
        dimension=dimension,
        risk_level=risk_level,
        reasoning=reasoning,
        citation_chunk_ids=[e.chunk_id for e in evidence],
        confidence=confidence,
    )
    return verdict, model_used


def run_assessment(db: Session, use_case_id: int) -> Assessment:
    """
    Executes a criteria-based assessment across all 10 governance dimensions,
    persists verdicts and citations, and rolls up an executive summary.
    """
    use_case = db.query(UseCase).filter(UseCase.id == use_case_id).first()
    if use_case is None:
        raise ValueError(f"UseCase ID {use_case_id} not found")

    assessment = Assessment(use_case_id=use_case.id, model_used="pending")
    db.add(assessment)
    db.flush()

    models_used = set()
    verdicts: List[DimensionVerdict] = []
    
    for dimension in GOVERNANCE_DIMENSIONS:
        verdict, model_used = _assess_single_dimension(db, use_case, dimension)
        verdict.assessment_id = assessment.id
        db.add(verdict)
        models_used.add(model_used)
        verdicts.append(verdict)

    assessment.model_used = ", ".join(sorted(models_used))
    assessment.overall_summary = _build_overall_summary(verdicts)

    db.commit()
    db.refresh(assessment)
    return assessment


def _build_overall_summary(verdicts: List[DimensionVerdict]) -> str:
    """Rolls up findings and calculates overall posture."""
    counts = {"High": 0, "Medium": 0, "Low": 0, "Insufficient Evidence": 0}
    for v in verdicts:
        counts[v.risk_level] = counts.get(v.risk_level, 0) + 1

    posture = "High Risk" if counts["High"] > 0 else ("Medium Risk" if counts["Medium"] > 0 else "Low Risk")
    return (
        f"Overall Posture: {posture} | Breakdown: {counts['High']} High, {counts['Medium']} Medium, "
        f"{counts['Low']} Low, {counts['Insufficient Evidence']} Insufficient Evidence across 10 dimensions."
    )