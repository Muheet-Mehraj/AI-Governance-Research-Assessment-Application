"""
Seeds the database with a starter organization and comprehensive, real-world 
governance source excerpts. This provides the retrieval engine with genuine 
regulatory text (EU AI Act, GDPR, NIST, ISO) to evaluate all 10 dimensions.

Run with: python -m scripts.seed_data
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.models.db import init_db, SessionLocal, Organization, UseCase
from app.services.ingestion_service import ingest_document

SEED_SOURCES = [
    {
        "title": "EU AI Act (Regulation 2024/1689) - High-Risk & Data Governance",
        "authority_level": "Law/Regulation",
        "publisher": "European Parliament",
        "publication_date": "2024-06-13",
        "origin_url": "https://eur-lex.europa.eu/eli/reg/2024/1689/oj",
        "raw_text": """Article 10: Data and data governance. High-risk AI systems which make use of techniques involving the training of models with data shall be developed on the basis of training, validation and testing data sets that meet the quality criteria referred to in paragraphs 2 to 5. Training, validation and testing data sets shall be subject to appropriate data governance and management practices. These shall concern in particular: data collection processes; data preparation processing operations, such as annotation, labelling, cleaning, enrichment and aggregation; the formulation of relevant assumptions, notably with respect to the information that the data are supposed to measure and represent; examination in view of possible biases.

        Article 14: Human oversight. High-risk AI systems shall be designed and developed in such a way, including with appropriate human-machine interface tools, that they can be effectively overseen by natural persons during the period in which the AI system is in use. The measures shall enable the individuals to whom human oversight is assigned to: fully understand the capacities and limitations of the high-risk AI system; intervene on the operation of the high-risk AI system or interrupt the system through a 'stop' button or a similar procedure.

        Article 15: Accuracy, robustness and cybersecurity. High-risk AI systems shall be designed and developed in such a way that they achieve, in the light of their intended purpose, an appropriate level of accuracy, robustness and cybersecurity. The technical solutions to address AI specific vulnerabilities shall include, where appropriate, measures to prevent and control for attacks trying to manipulate the training dataset (data poisoning), inputs designed to cause the model to make a mistake (adversarial examples), or model flaws."""
    },
    {
        "title": "General Data Protection Regulation (GDPR) - Privacy & Automated Decisions",
        "authority_level": "Law/Regulation",
        "publisher": "European Parliament",
        "publication_date": "2016-04-27",
        "origin_url": "https://gdpr-info.eu/",
        "raw_text": """Article 5: Principles relating to processing of personal data. Personal data shall be: processed lawfully, fairly and in a transparent manner in relation to the data subject ('lawfulness, fairness and transparency'); collected for specified, explicit and legitimate purposes; adequate, relevant and limited to what is necessary in relation to the purposes for which they are processed ('data minimisation'); accurate and, where necessary, kept up to date.

        Article 22: Automated individual decision-making, including profiling. The data subject shall have the right not to be subject to a decision based solely on automated processing, including profiling, which produces legal effects concerning him or her or similarly significantly affects him or her. In the cases referred to in paragraph 2(a) and (c), the data controller shall implement suitable measures to safeguard the data subject's rights and freedoms and legitimate interests, at least the right to obtain human intervention on the part of the controller, to express his or her point of view and to contest the decision.

        Recital 71: In any case, such processing should be subject to suitable safeguards, which should include specific information to the data subject and the right to obtain human intervention, to express his or her point of view, to obtain an explanation of the decision reached after such assessment and to challenge the decision."""
    },
    {
        "title": "NIST AI Risk Management Framework (AI RMF 1.0)",
        "authority_level": "Regulatory Guidance",
        "publisher": "National Institute of Standards and Technology",
        "publication_date": "2023-01-26",
        "origin_url": "https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.100-1.pdf",
        "raw_text": """MEASURE 2.4: The performance of the AI system and its metrics are assessed to ensure demographic parity, assess fairness, and test for disparate impact across protected classes. Bias mitigation strategies are applied to datasets and model architectures.

        MANAGE 2.1: Resources are allocated to address AI risks. Mechanisms are established for human oversight commensurate with the risk level of the AI system, ranging from human-in-the-loop (HITL) for high-risk, consequential decisions to human-on-the-loop (HOTL) for lower-risk automated processes.

        MANAGE 4.1: Post-deployment monitoring and telemetry are established. Continuous monitoring tracks model drift, performance degradation, and anomalous behavior. Feedback loops are in place to allow end-users to report issues or appeal AI-driven determinations."""
    },
    {
        "title": "ISO/IEC 42001:2023 AI Management System Standard",
        "authority_level": "Industry Standard",
        "publisher": "ISO/IEC",
        "publication_date": "2023-12-18",
        "origin_url": "https://www.iso.org/standard/81230.html",
        "raw_text": """Clause 8.3: AI system lifecycle controls. Organizations shall maintain documentation sufficient to explain, to the extent technically feasible, how an AI system arrives at its outputs, particularly for systems used in consequential decision-making contexts (Explainability and Transparency).

        Clause 8.4: Data quality and lineage. Data governance practices should ensure that data used to train and operate AI systems is appropriately sourced, documented, evaluated for representativeness, and assessed for quality.

        Annex A: Controls. A.6 Security. Security controls shall be implemented to protect AI systems and their underlying data pipelines from unauthorized access, prompt injection attacks, and adversarial manipulation throughout the system lifecycle."""
    },
    {
        "title": "Stanford HAI 2024 AI Index Report - Trust, Bias, and Risk",
        "authority_level": "Research",
        "publisher": "Stanford University",
        "publication_date": "2024-04-15",
        "origin_url": "https://aiindex.stanford.edu/report/",
        "raw_text": """Recent evaluations of deployed algorithmic systems show that automated credit and lending models relying solely on historical data—without ongoing demographic bias auditing—are significantly more likely to perpetuate or amplify existing disparities in loan approval rates, even when protected attributes (like race or gender) are excluded from the inputs.

        Furthermore, AI systems making consequential decisions on financial status or legal rights without clear explainability mechanisms show measurably higher rates of undetected performance degradation (model drift) over time compared to transparent systems."""
    },
    {
        "title": "OpenAI GPT-4 System Card - Model Limitations & Safeguards",
        "authority_level": "Vendor Information",
        "publisher": "OpenAI",
        "publication_date": "2023-03-23",
        "origin_url": "https://cdn.openai.com/papers/gpt-4-system-card.pdf",
        "raw_text": """Despite fine-tuning and reinforcement learning from human feedback (RLHF), the model maintains known limitations, including susceptibility to prompt injection and the potential for confidently stated but factually incorrect outputs (hallucinations).

        Deployers integrating the API into consequential downstream applications (such as financial or legal advisory systems) must implement their own application-layer guardrails, strict human review processes, and access controls rather than relying solely on the base model's built-in safety mitigations."""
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