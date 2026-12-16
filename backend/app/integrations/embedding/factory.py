from functools import lru_cache

from app.core.config import settings

from .base import BaseEmbedder
from .ollama_embedder import OllamaEmbedder
from .voyage_embedder import VoyageEmbedder


@lru_cache(maxsize=1)
def get_embeder() -> BaseEmbedder:
    """
    Reads settings and returns a cached instance of the embedder class
    """
    if settings.embedding.provider == "ollama":
        return OllamaEmbedder(
            model=settings.embedding.model,
            api_key=settings.embedding.api_key.get_secret_value(),
            base_url=settings.embedding.base_url,
            dimensions=settings.embedding.dimensions,
        )
    elif settings.embedding.provider == "voyage":
        return VoyageEmbedder(
            model=settings.embedding.model,
            api_key=settings.embedding.api_key.get_secret_value(),
            base_url=settings.embedding.base_url,
            dimensions=settings.embedding.dimensions,
        )
    else:
        raise RuntimeError(
            f"Unknown embedding provider: {settings.embedding.provider}. Available providers: [ollama, voyage]"
        )
