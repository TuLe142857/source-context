"""FastAPI application entry point."""

import inspect
import logging
import time
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from app.api.exception_handlers import register_exception_handlers
from app.api.middleware import RequestDurationMiddleware
from app.api.router import api_router, health_router, mcp_router
from app.core.config import settings
from app.core.logging import configure_logging
from app.engine.graph.init_db import ensure_neo4j_schema
from app.infra.postgres import database
from app.infra.qdrant import get_qdrant_client
from app.infra.redis import get_redis_async_client
from app.infra.s3 import ensure_bucket, get_s3_client
from app.model.base import init_db

from .worker import celery_worker  # noqa: F401

logger = logging.getLogger(__name__)


async def start_up(name: str, func: Callable[..., Awaitable[Any] | Any], *args: Any) -> None:
    logger.info("Starting up %s...", name)
    start = time.perf_counter()
    if inspect.iscoroutinefunction(func):
        result = await func(*args)
    else:
        result = await run_in_threadpool(func, *args)
    if inspect.isawaitable(result):
        await result
    logger.info("Starting up %s: OK (%.1f ms)", name, (time.perf_counter() - start) * 1000)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
    logger.info("Application pre starting")
    start = time.perf_counter()

    # Check infrastructure
    await start_up("Postgres", init_db, database.engine)
    await start_up("Neo4j", ensure_neo4j_schema)
    await start_up("S3", ensure_bucket, get_s3_client(), settings.s3.bucket)
    await start_up("Qdrant", lambda: get_qdrant_client().get_collections())
    await start_up("Redis", lambda: get_redis_async_client().ping())

    logger.info("Application started (%.1f ms)", (time.perf_counter() - start) * 1000)

    yield

    await database.engine.dispose()
    logger.info("Database disconnected.")


def create_app() -> FastAPI:
    """Create and configure a FastAPI application instance."""

    configure_logging(settings.log_level, settings.log_format)

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Source code indexing and retrieval API for the Source Context MCP platform.",
        debug=settings.debug,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.add_middleware(RequestDurationMiddleware)

    register_exception_handlers(application)
    application.include_router(health_router)
    application.include_router(api_router)
    application.include_router(mcp_router)

    return application


app = create_app()
