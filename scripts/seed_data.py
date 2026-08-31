import os
from sqlalchemy.orm import Session
from app.models.db import SessionLocal, init_db, Organization, SourceDocument, SourceChunk
from app.clients.embedding_client import get_embedding_client

# Ensure this module name matches your actual file name (e.g., vector_store.py)
from app.clients.vector_store import get_vector_store

SAMPLE_DOCS = [
    {
        "title": "EU Artificial Intelligence Act (Regulation 2024/1689)",
        "authority_level": "Law/Regulation",
        "chunks": [
            "Article 14 Human Oversight: High-risk AI systems shall be designed and developed in such a way, including with appropriate human-machine interface tools, that they can be effectively overseen by natural persons during the period in which the AI system is in use.",
            "Article 10 Data and Data Governance: High-risk AI systems which make use of techniques involving the training of AI models with data shall be developed on the basis of training, validation and testing data sets that meet quality criteria concerning bias prevention and privacy.",
            "Article 13 Transparency and Provision of Information to Deployers: High-risk AI systems shall be designed to ensure their operation is sufficiently transparent to enable deployers to interpret the system's output and use it appropriately.",
            "Article 6 Classification Rules for High-Risk AI Systems: AI systems used for credit scoring or evaluating creditworthiness of natural persons are classified as high-risk AI systems requiring mandatory conformity assessments.",
            "Article 15 Accuracy, Robustness and Cybersecurity: High-risk AI systems shall achieve an appropriate level of accuracy, robustness, cybersecurity, and resilience against adversarial exploitation throughout their lifecycle."
        ]
    },
    {
        "title": "NIST AI Risk Management Framework (AI RMF 1.0)",
        "authority_level": "Standard/Framework",
        "chunks": [
            "GOVERN 1.2: AI systems must have clearly documented operational risks, monitoring mechanisms, and automated incident response protocols.",
            "MEASURE 2.5: AI system performance, bias metrics, and model degradation must be continuously monitored across production deployment lifetimes.",
            "MAP 1.5: Document the organizational impact, automated decision severity, and individual harm potential of autonomous algorithmic systems."
        ]
    },
    {
        "title": "General Data Protection Regulation (GDPR) - Regulation (EU) 2016/679",
        "authority_level": "Law/Regulation",
        "chunks": [
            "Article 22 Automated individual decision-making, including profiling: The data subject shall have the right not to be subject to a decision based solely on automated processing, including profiling, which produces legal effects concerning him or her.",
            "Article 5 Principles relating to processing of personal data: Personal data shall be processed lawfully, fairly and in a transparent manner in relation to the data subject, and limited to what is necessary."
        ]
    }
]

def run():
    init_db()
    db: Session = SessionLocal()
    embedder = get_embedding_client()
    vector_store = get_vector_store()  # <-- FIXED

    try:
        org = db.query(Organization).first()
        if not org:
            org = Organization(name="Demo Financial Services Co.", industry="Financial Services")
            db.add(org)
            db.commit()
            db.refresh(org)

        if db.query(SourceDocument).count() == 0:
            all_chunks = []
            chunk_metadata = []
            faiss_counter = 0
            
            for doc_data in SAMPLE_DOCS:
                doc = SourceDocument(
                    title=doc_data["title"],
                    authority_level=doc_data["authority_level"]
                )
                db.add(doc)
                db.commit()
                db.refresh(doc)

                for chunk_text in doc_data["chunks"]:
                    chunk = SourceChunk(
                        document_id=doc.id,
                        text=chunk_text,
                        faiss_index_id=faiss_counter
                    )
                    db.add(chunk)
                    db.commit()
                    db.refresh(chunk)

                    all_chunks.append(chunk_text)
                    chunk_metadata.append({"chunk_id": chunk.id})  # <-- FIXED: Now passes a dict
                    faiss_counter += 1

            if all_chunks:
                embeddings = embedder.embed_batch(all_chunks)
                vector_store.add(embeddings, chunk_metadata)
                vector_store.persist()  # <-- FIXED
            print("Successfully seeded all dimensions and rebuilt vector store.")
    except Exception as e:
        db.rollback()
        print(f"Database error during seed: {e}")
        raise
    finally:
        db.close()

if __name__ == "__main__":
    run()