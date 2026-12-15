"""FastAPI dependencies for infrastructure resources (database, Redis, Qdrant)."""

from collections.abc import AsyncGenerator
from typing import Annotated

from fastapi import Depends
from qdrant_client import QdrantClient
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.postgres import database
from app.infra.qdrant import get_qdrant_client
from app.infra.redis import get_redis_async_client
from app.retrieval.retriever import CodeRetriever


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Provides an asynchronous database session for FastAPI dependencies.

    Yields:
        AsyncGenerator[AsyncSession, None]: The async database session.
    """
    async with database.async_session_factory() as session:
        yield session


def get_vector_retriever(
    qdrant_client: Annotated[QdrantClient, Depends(get_qdrant_client)],
) -> CodeRetriever:
    return CodeRetriever(client=qdrant_client)


def get_redis() -> Redis:
    return get_redis_async_client(db=0)


DBSession = Annotated[AsyncSession, Depends(get_db)]

RedisDep = Annotated[Redis, Depends(get_redis)]

CodeRetrieverDep = Annotated[CodeRetriever, Depends(get_vector_retriever)]
