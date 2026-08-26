"""
Seeds the database with a starter organization and a handful of real,
publicly available governance source excerpts so the app is demonstrable
immediately after setup. This is sample/synthetic seed data — the ingestion
pipeline itself works identically for ANY new source added later.

Run with: python -m scripts.seed_data
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.models.db import init_db, SessionLocal, Organization, UseCase
from app.services.ingestion_service import ingest_document

# NOTE: These are short illustrative excerpts for demo/seed purposes.
# For the real submission, replace with actual sourced text from EU AI Act,
# NIST AI RMF, sector regulator guidance, etc., with real origin_url values.
SEED_SOURCES = [
    {
        "title": "EU AI Act - High-Risk System Requirements (Illustrative Excerpt)",
        "authority_level": "Law/Regulation",
        "publisher": "European Parliament and Council of the European Union",
        "publication_date": "2024-06-13",
        "origin_url": "https://artificialintelligenceact.eu/",
        "raw_text": """High-risk AI systems shall be designed and developed in such a way
        that they can be effectively overseen by natural persons during the period in which
        they are in use.

        High-risk AI systems shall be accompanied by instructions for use that include
        concise, complete, correct and clear information that is relevant, accessible and
        comprehensible to users.

        Providers of high-risk AI systems shall put a quality management system in place
        that ensures compliance, including a risk management system that is a continuous
        iterative process run throughout the entire lifecycle of the AI system.

        High-risk AI systems shall be designed and developed with capabilities enabling
        automatic recording of events (logs) while the system is operating, to a level that
        ensures a level of traceability appropriate to the intended purpose of the system.

        Training, validation and testing data sets shall be relevant, sufficiently
        representative, and to the best extent possible, free of errors and complete, taking
        into account the intended purpose of the AI system, to minimise discriminatory
        outcomes.""",
    },
    {
        "title": "NIST AI Risk Management Framework - Core Functions (Illustrative Excerpt)",
        "authority_level": "Regulatory Guidance",
        "publisher": "National Institute of Standards and Technology (NIST)",
        "publication_date": "2023-01-26",
        "origin_url": "https://www.nist.gov/itl/ai-risk-management-framework",
        "raw_text": """The GOVERN function establishes and monitors a culture of risk management
        within organizations developing, deploying, or acquiring AI systems, including policies,
        processes, and accountability structures.

        The MAP function establishes the context to frame risks related to an AI system,
        including identifying the intended purpose, potential impacts, and stakeholders who
        may be affected by the system's decisions.

        The MEASURE function employs quantitative, qualitative, or mixed-method tools to
        analyze, assess, benchmark, and monitor AI risk and related impacts, including
        testing for bias and evaluating model performance across different subpopulations.

        The MANAGE function entails allocating risk resources to mapped and measured risks
        on a regular basis, including plans to respond to, recover from, and communicate
        about incidents.

        Organizations should establish mechanisms for human oversight commensurate with
        the risk level of the AI system, ranging from human-in-the-loop for high-risk
        decisions to periodic human review for lower-risk automated processes.""",
    },
    {
        "title": "ISO/IEC 42001 AI Management System - Key Principles (Illustrative Excerpt)",
        "authority_level": "Industry Standard",
        "publisher": "International Organization for Standardization (ISO)",
        "publication_date": "2023-12-18",
        "origin_url": "https://www.iso.org/standard/81230.html",
        "raw_text": """Organizations implementing AI management systems should establish clear
        accountability for AI system outcomes, including designated roles responsible for
        monitoring model performance and addressing identified issues.

        Data governance practices should ensure that data used to train and operate AI
        systems is appropriately sourced, documented, and assessed for quality and
        representativeness relevant to the system's intended use.

        Organizations should maintain documentation sufficient to explain, to the extent
        technically feasible, how an AI system arrives at its outputs, particularly for
        systems used in consequential decision-making contexts.

        Security controls should be implemented to protect AI systems and their underlying
        data and models from unauthorized access, tampering, or adversarial manipulation
        throughout the system lifecycle.

        Continuous monitoring processes should be established to detect model drift,
        performance degradation, or emerging risks after deployment, with defined
        escalation procedures.""",
    },
    {
        "title": "Stanford HAI AI Index Report - Governance Findings (Illustrative Excerpt)",
        "authority_level": "Research",
        "publisher": "Stanford Institute for Human-Centered AI",
        "publication_date": "2024-04-15",
        "origin_url": "https://hai.stanford.edu/research/ai-index-report",
        "raw_text": """Academic research indicates that AI systems making consequential decisions
        without clear explainability mechanisms show measurably higher rates of undetected
        performance degradation over time compared to systems with built-in monitoring and
        explanation capabilities.

        Studies of deployed credit and lending models found that automated systems relying
        solely on historical data without ongoing bias auditing were significantly more likely
        to perpetuate or amplify existing disparities in loan approval rates across demographic
        groups, even when protected attributes were not directly used as model inputs.""",
    },
    {
        "title": "OpenAI GPT-4 System Card - Safety Mitigations (Illustrative Excerpt)",
        "authority_level": "Vendor Information",
        "publisher": "OpenAI",
        "publication_date": "2023-03-23",
        "origin_url": "https://cdn.openai.com/papers/gpt-4-system-card.pdf",
        "raw_text": """Vendor documentation for large language models typically describes
        fine-tuning and reinforcement learning from human feedback (RLHF) methods used to
        reduce harmful outputs, along with known limitations such as susceptibility to
        prompt injection and the potential for confidently stated but factually incorrect
        outputs (hallucination).

        Vendors generally recommend that deployers implement their own guardrails,
        human review processes, and monitoring rather than relying solely on the base
        model's built-in safety mitigations, particularly for consequential use cases.""",
    },
    {
        "title": "Industry Blog: Practical GenAI Security Tips for Banking (Illustrative Excerpt)",
        "authority_level": "General Web Content",
        "publisher": "FinTech Insider (industry blog)",
        "publication_date": "2024-02-10",
        "origin_url": "https://example.com/blog/genai-banking-security-tips",
        "raw_text": """General industry commentary suggests that financial institutions
        deploying generative AI assistants should rotate API keys regularly, use
        retrieval-augmented generation to ground responses in verified internal data
        rather than relying on the model's training data alone, and log all customer-facing
        AI interactions for later audit and dispute resolution.

        This type of guidance reflects informal industry practice and commentary rather
        than a binding regulatory or standards-body requirement, and should be weighted
        accordingly relative to Law/Regulation or Regulatory Guidance sources.""",
    },
]

SEED_USE_CASES = [
    {
        "title": "Autonomous Credit Decisioning Engine",
        "description": (
            "A machine learning model that automatically evaluates consumer loan "
            "applications and approves or denies credit limits without manual "
            "underwriter review. Uses credit bureau history, bank statement data, "
            "employment information, and applicant demographic data including age "
            "and zip code. Deployed directly in the core banking loan origination "
            "pipeline with no human-in-the-loop step before a denial is issued to "
            "the applicant."
        ),
    },
    {
        "title": "Generative AI Wealth Management Assistant",
        "description": (
            "An LLM-powered chatbot embedded in a retail banking mobile app that "
            "gives customers personalized investment recommendations and portfolio "
            "rebalancing suggestions based on their stated risk tolerance, transaction "
            "history, and live market data feeds. Recommendations are advisory only "
            "and require the customer to manually confirm any trade."
        ),
    },
    {
        "title": "Real-Time Transaction Fraud Screening System",
        "description": (
            "A graph neural network that scores wire transfers and card transactions "
            "in real time to flag potential fraud or money laundering. Uses transaction "
            "metadata, device fingerprinting, IP geolocation, and historical account "
            "linkage graphs. Flagged transactions are held for manual review by a "
            "compliance analyst before being released or blocked."
        ),
    },
]


def main():
    init_db()
    db = SessionLocal()
    try:
        org = db.query(Organization).filter(Organization.name == "Demo Financial Services Co.").first()
        if org is None:
            org = Organization(name="Demo Financial Services Co.", industry="Financial Services")
            db.add(org)
            db.commit()
            db.refresh(org)
            print(f"Created organization: {org.name} (id={org.id})")
        else:
            print(f"Organization already exists (id={org.id})")

        for source in SEED_SOURCES:
            doc = ingest_document(
                db=db,
                title=source["title"],
                authority_level=source["authority_level"],
                raw_text=source["raw_text"],
                origin_url=source["origin_url"],
                publisher=source["publisher"],
                publication_date=source["publication_date"],
            )
            print(f"Ingested '{doc.title}' -> {len(doc.chunks)} chunks")

        existing_titles = {uc.title for uc in db.query(UseCase).filter(UseCase.organization_id == org.id).all()}
        for uc in SEED_USE_CASES:
            if uc["title"] in existing_titles:
                print(f"Use case already exists, skipping: {uc['title']}")
                continue
            use_case = UseCase(
                organization_id=org.id,
                title=uc["title"],
                description=uc["description"],
            )
            db.add(use_case)
            db.commit()
            db.refresh(use_case)
            print(f"Created use case '{use_case.title}' (id={use_case.id})")

        print(
            "\nSeed complete. Realistic use cases are already created — "
            "POST to /api/use-cases/{id}/assess to run an assessment, "
            "or submit a brand-new use case via the UI to test the live/dynamic path."
        )
    finally:
        db.close()


if __name__ == "__main__":
    main()
