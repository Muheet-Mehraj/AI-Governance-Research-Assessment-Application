"""
LLM client wrapping Groq, with a fallback chain across models.

This is the enterprise-readiness feature: Groq has deprecated multiple
models in 2026 (llama-3.3-70b-versatile, compound). Rather than hard-coding
one model name throughout the app, every call goes through this client,
which tries settings.model_fallback_chain in order and only raises once
every model in the chain has failed. Swapping providers entirely (e.g. to
a local Ollama model) means implementing this same interface — nothing
else in the app changes.
"""
import json
import logging
from typing import Optional
from groq import Groq
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from app.core.config import settings

logger = logging.getLogger("llm_client")


class AllModelsFailedError(Exception):
    """Raised only when every model in the fallback chain has been exhausted."""
    pass


class LLMClient:
    def __init__(self):
        self._client = Groq(api_key=settings.groq_api_key)
        self.fallback_chain = settings.model_fallback_chain

    @retry(
        stop=stop_after_attempt(2),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        retry=retry_if_exception_type(Exception),
        reraise=True,
    )
    def _call_model(self, model: str, system_prompt: str, user_prompt: str, json_mode: bool) -> str:
        kwargs = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.2,
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        response = self._client.chat.completions.create(**kwargs)
        return response.choices[0].message.content

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        json_mode: bool = True,
    ) -> tuple[str, str]:
        """
        Tries each model in the fallback chain in order.
        Returns (raw_text_response, model_that_actually_answered).
        Raises AllModelsFailedError only if every model in the chain fails.
        """
        last_error: Optional[Exception] = None

        for model in self.fallback_chain:
            try:
                logger.info(f"Attempting LLM call with model={model}")
                result = self._call_model(model, system_prompt, user_prompt, json_mode)
                return result, model
            except Exception as e:
                logger.warning(f"Model {model} failed: {e}. Trying next in fallback chain.")
                last_error = e
                continue

        raise AllModelsFailedError(
            f"All models in fallback chain exhausted: {self.fallback_chain}. Last error: {last_error}"
        )


_llm_client_instance = None


def get_llm_client() -> LLMClient:
    global _llm_client_instance
    if _llm_client_instance is None:
        _llm_client_instance = LLMClient()
    return _llm_client_instance
