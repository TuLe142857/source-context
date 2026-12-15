from app.core.config import settings

from .base import BaseLLMClient
from .ollama_llm import OllamaLLMClient
from .openai_llm import OpenAILLMClient


def get_llm_client() -> BaseLLMClient:
    """
    Read settings and return an instance of the LLM client
    """
    if settings.llm.provider is None:
        raise RuntimeError("No LLM provider configured")

    if settings.llm.provider == "ollama":
        return OllamaLLMClient(
            model=settings.llm.model,
            api_key=settings.llm.api_key.get_secret_value(),
            base_url=settings.llm.base_url,
        )
    elif settings.llm.provider == "openai":
        return OpenAILLMClient(
            model=settings.llm.model,
            api_key=settings.llm.api_key.get_secret_value(),
            base_url=settings.llm.base_url,
        )
    else:
        raise RuntimeError(
            f"Unknown LLM provider: {settings.llm.provider}. Available providers: [ollama, openai]"
        )
