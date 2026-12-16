"""Serialize graph writers and changes to the set of projects in a repository."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession

# PostgreSQL's two-int advisory lock namespace. The second key is repositories.id.
_NAMESPACE = 0x53434958


async def try_mutation_lock(db: AsyncSession, repo_id: int) -> bool:
    """Hold the same writer key until the API transaction commits or rolls back."""
    return bool(
        await db.scalar(
            text("SELECT pg_try_advisory_xact_lock(:namespace, :repo)"),
            {"namespace": _NAMESPACE, "repo": repo_id},
        )
    )


@asynccontextmanager
async def repository_writer(db: AsyncSession, repo_id: int) -> AsyncIterator[AsyncConnection | None]:
    """Pin one PostgreSQL session, independent of short job progress transactions."""
    engine = db.bind
    if not isinstance(engine, AsyncEngine):
        raise TypeError("Repository writer requires an engine-bound session")
    params = {"namespace": _NAMESPACE, "repo": repo_id}
    async with engine.connect() as connection:
        try:
            acquired = await connection.scalar(text("SELECT pg_try_advisory_lock(:namespace, :repo)"), params)
            await connection.commit()
        except BaseException:
            # An interrupted acquisition might already have granted a session lock.
            await connection.invalidate()
            raise
        if not acquired:
            yield None
            return
        try:
            yield connection
        finally:
            try:
                await connection.rollback()
                await connection.execute(text("SELECT pg_advisory_unlock(:namespace, :repo)"), params)
                await connection.commit()
            except BaseException:
                await connection.invalidate()
                raise


async def verify_writer(connection: AsyncConnection, repo_id: int) -> None:
    """Reject a lost or reconnected session without ever re-acquiring its lock."""
    held = await connection.scalar(
        text("""
        SELECT EXISTS (
            SELECT 1 FROM pg_locks
            WHERE locktype = 'advisory' AND pid = pg_backend_pid() AND granted
              AND classid = :namespace AND objid = :repo AND objsubid = 2
        )
    """),
        {"namespace": _NAMESPACE, "repo": repo_id},
    )
    await connection.commit()
    if not held:
        raise RuntimeError(f"Lost repository writer lock for {repo_id}")
