"""
Centralized configuration. Every environment-specific value lives here,
loaded from .env — nothing is hard-coded in business logic.
"""
from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):
    groq_api_key: str = ""

    groq_primary_model: str = "openai/gpt-oss-120b"
    groq_fallback_models: str = "qwen/qwen3.6-27b,openai/gpt-oss-20b"

    embedding_model: str = "all-MiniLM-L6-v2"

    database_url: str = "sqlite:///./data/governance.db"

    faiss_index_path: str = "./data/index/governance.index"
    faiss_metadata_path: str = "./data/index/governance_meta.json"

    top_k_per_dimension: int = 4
    min_similarity_score: float = 0.35

    class Config:
        env_file = ".env"

    @property
    def model_fallback_chain(self) -> List[str]:
        """Ordered list of models to try: primary first, then fallbacks."""
        chain = [self.groq_primary_model]
        chain += [m.strip() for m in self.groq_fallback_models.split(",") if m.strip()]
        return chain


settings = Settings()

# The fixed set of governance assessment dimensions.
# Kept as a config-level constant (not hard-coded per-use-case logic) so
# adding a new dimension later is a one-line change here + a schema update,
# not a rewrite of the assessment pipeline.
GOVERNANCE_DIMENSIONS = [
    "Data",
    "Privacy",
    "Bias/Fairness",
    "Human Oversight",
    "Explainability",
    "Security",
    "Decision Impact",
    "Regulatory Exposure",
    "Model Risk",
    "Monitoring",
]

# Authority levels a governance source can be tagged with, ordered from
# most to least binding. The system must distinguish between these when
# presenting evidence — a Law carries different weight than a blog post,
# even if both are retrieved as "relevant."
#
# Kept as a plain list (not a DB enum) so adding a 7th tier later is a
# one-line change here, not a schema migration.
SOURCE_AUTHORITY_LEVELS = [
    "Law/Regulation",
    "Regulatory Guidance",
    "Industry Standard",
    "Research",
    "Vendor Information",
    "General Web Content",
]
