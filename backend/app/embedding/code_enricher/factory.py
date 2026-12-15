from app.core.config import settings
from app.integrations.llm import get_llm_client

from .base import CodeEnricher
from .llm_code_enricher import LLMCodeEnricher
from .static_code_enricher import StaticCodeEnricher


def get_code_enricher() -> CodeEnricher:
    """Reads settings and returns the matching enricher.

    Returns:
        CodeEnricher: LLMCodeEnricher if an LLM provider is configured, otherwise StaticCodeEnricher.
    """
    if settings.llm.provider is not None:
        # db 1 is used by Celery, so summaries are cached in db 2
        return LLMCodeEnricher(
            get_llm_client(), redis_cache_url=settings.redis.url(db=2)
        )
    return StaticCodeEnricher()
