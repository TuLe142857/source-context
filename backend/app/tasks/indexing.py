"""Indexing job: the pipeline that turns one commit of a repository into its code graph.

Steps, in order (``execute_repository_indexing_pipeline``):

1. ``checkout_source``: clone or update the branch and check out the job's commit.
2. ``start_project_build``: per project, a temporary ``ProjectNodeModel`` (negative ``uid``,
   status ``building``) that every later step writes under. Readers keep seeing the graph in
   use until step 8.
3. ``store_code_graph``: per project, parse every source file to UAST and save it to Neo4j,
   its source to S3. Returns ``{path: file_uid}`` of the files saved in this run.
4. ``run_scip_indexer``: per project, SCIP index of the checked out source, if the language
   has an indexer.
5. ``build_call_graph``: per project, ``REFERENCE_TO`` edges from the SCIP index.
6. ``build_api_map``: per project, API endpoints and calls.
7. ``build_embeddings``: per project, vectors in Qdrant and node summaries in Neo4j.
8. ``publish_project_builds``: swap every new graph in, in one transaction.
9. ``finalize``: mark the projects indexed at the job's commit and the job SUCCESS.

When a step fails, the job's graphs are marked ``failed`` and the graphs in use stay as they
were; a separate garbage collector deletes the leftovers (see ``engine/graph/project_build``).

Steps 5 and 6 read file sources from S3, not from the checkout. Only steps 3 and 4 need it.
"""

import asyncio
import logging
from pathlib import Path
import re
from typing import Any
from celery import shared_task  # type: ignore[import-untyped]

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.embedding.cache import get_vector_cache
from app.embedding.code_enricher import get_code_enricher
from app.integrations.embedding import get_embeder
from app.infra.qdrant import QdrantVectorStore
from app.core.config import settings
from app.infra.postgres import database
from app.embedding.embedding_pipeline import embedding_uast_batch
from app.embedding.utils import extract_summarizable_nodes, EnrichedNodeData
from app.enums import IndexingJobStatus
from app.engine.api_map import build_api_map_for_project
from app.engine.graph import (
    build_call_graph_for_project,
    fail_project_builds,
    publish_project_builds,
    save_file_node,
    start_project_build,
)
from app.engine.graph.init_db import ensure_neo4j_schema
from app.model.indexing_job import IndexingJob
from app.model.project import Project
from app.model.repository import Repository
from app.util.repository_path import repository_source_path
from app.engine.parser import UnsupportedLanguageError
from app.engine.language_registry import get_language_registry
from app.engine.parser.uast import UASTNode
from app.repository_manager import RepositoryManager
from app.engine.scip.proto import scip_pb2

logger = logging.getLogger(__name__)

PROGRESS_PCT: dict[str, int] = {
    "checkout_source": 20,
    "store_code_graph": 40,
    "analyze_code": 70,
    "build_embeddings": 90,
    "publish_project_builds": 95,
    "finalize": 100,
}
"""``IndexingJob.progress_pct`` reached when each step starts; ``analyze_code`` covers
``run_scip_indexer``, ``build_call_graph`` and ``build_api_map``."""

IGNORED_DIRECTORIES = frozenset({"node_modules", "__pycache__", "venv", ".venv"})
"""Directories never parsed, besides hidden ones (``.git``, ``.idea``...)."""


async def checkout_source(
    repo: Repository,
    commit_sha: str,
    db: AsyncSession,
) -> Path:
    """Clones/updates the repository branch and checks out ``commit_sha``.

    Supports private repositories by resolving the owner's GitHub App installation ID.

    Args:
        repo (Repository): Repository (one branch) to download.
        commit_sha (str): Commit the indexing job targets.
        db (AsyncSession): Database session.

    Returns:
        Path: Local directory of the checked out source.
    """
    from app.repository_manager.resolver import resolve_repository_installation_id

    installation_id = await resolve_repository_installation_id(db=db, repo=repo)
    destination = repository_source_path(repo.id)

    logger.info(
        "Cloning/updating branch %s of repository %s at commit %s (installation_id=%s) to %s",
        repo.branch_name,
        repo.name,
        commit_sha,
        installation_id,
        destination,
    )

    repo_manager = RepositoryManager(
        app_settings=settings,
        timeout_seconds=settings.git.git_command_timeout_seconds,
    )
    metadata = await asyncio.to_thread(
        repo_manager.clone_or_update_branch,
        repository_url=repo.git_url,
        branch_name=repo.branch_name,
        destination=destination,
        installation_id=installation_id,
        commit_sha=commit_sha,
    )

    logger.info(
        "Checkout complete: branch %s cloned to %s (commit: %s)",
        repo.branch_name,
        destination,
        metadata.commit_sha,
    )
    return destination


def list_source_files(project_root: Path) -> list[Path]:
    """Every file under ``project_root``, hidden and ``IGNORED_DIRECTORIES`` excluded.

    Args:
        project_root: Directory of the project inside the checkout.

    Returns:
        Absolute paths of the files, whatever their language.
    """

    return [
        file
        for file in project_root.rglob("*")
        if file.is_file()
        and not any(
            part.startswith(".") or part in IGNORED_DIRECTORIES
            for part in file.relative_to(project_root).parts
        )
    ]


def store_code_graph(
    project_node_uid: int, project_root: Path
) -> tuple[dict[str, str], list[UASTNode]]:
    """Parse every source file of a project and save it: UAST to Neo4j, source to S3.

    Files of a language without a parser are skipped.

    Args:
        project_node_uid (int): ``uid`` of the job's temporary ``ProjectNodeModel`` of the
            project, from ``start_project_build``.
        project_root (Path): Directory of the project inside the checkout.

    Returns:
        tuple[dict[str, str], list[UASTNode]]: relative path -> ``FileNodeModel.uid`` of the
        files saved in this run, and their UAST roots. The roots are only kept for
        ``build_embeddings``.

    Raises:
        ValueError: If ``project_root`` is not a directory.
    """

    if not project_root.is_dir():
        raise ValueError(f"Invalid root path {project_root}")

    files = list_source_files(project_root)
    logger.info(
        "Storing code graph %d from %s: %d files",
        project_node_uid,
        project_root,
        len(files),
    )

    file_uids: dict[str, str] = {}
    file_roots: list[UASTNode] = []
    registry = get_language_registry()
    for file in files:
        relative_path = file.relative_to(project_root).as_posix()
        try:
            parser = registry.get_parser_for_file(file.name)
            converter = registry.get_converter_for_file(file.name)
        except UnsupportedLanguageError:
            logger.debug("No parser for %s, skipping", relative_path)
            continue

        source = file.read_bytes()
        root = converter.convert(parser.parse(source), source, relative_path)
        save_file_node(root, project_node_uid, source)
        file_uids[relative_path] = root.id
        file_roots.append(root)
        logger.debug("Stored %s", relative_path)

    logger.info("Code graph %d stored: %d files", project_node_uid, len(file_uids))
    return file_uids, file_roots


def run_scip_indexer(language: str, project_root: Path) -> scip_pb2.Index | None:
    """SCIP index of a project, built in the language's sandbox.

    Args:
        language (str): Language of the project.
        project_root (Path): Directory of the project inside the checkout.

    Returns:
        scip_pb2.Index | None: The index, or ``None`` when the language has no SCIP sandbox.
    """

    sandbox = get_language_registry().get_scip_sandbox(language)
    if sandbox is None:
        logger.warning(
            "No SCIP sandbox for language %s: call graph skipped, API map without SCIP",
            language,
        )
        return None

    relative_root = project_root.relative_to(settings.git.repository_workspace_root)
    index = scip_pb2.Index()
    index.ParseFromString(sandbox.index(str(relative_root)))
    logger.info("SCIP index of %s: %d documents", project_root, len(index.documents))
    return index


def build_call_graph(
    project_id: int, file_uids: dict[str, str], index: scip_pb2.Index | None
) -> None:
    """``REFERENCE_TO`` edges between the UAST nodes of a project; skipped without SCIP index.

    Args:
        project_id (int): Project ID.
        file_uids (dict[str, str]): Files saved by ``store_code_graph`` in this run.
        index (scip_pb2.Index | None): SCIP index from ``run_scip_indexer``.
    """

    if index is None:
        logger.info("No SCIP index for project_id=%d: call graph skipped", project_id)
        return
    build_call_graph_for_project(project_id, file_uids, index)


def build_api_map(
    project_id: int,
    project_node_uid: int,
    file_uids: dict[str, str],
    index: scip_pb2.Index | None,
) -> dict[str, int]:
    """API endpoints and calls of a project. Never fails the job: the API map is derived data.

    Args:
        project_id (int): Postgres project ID.
        project_node_uid (int): ``uid`` of the job's temporary ``ProjectNodeModel``.
        file_uids (dict[str, str]): Files saved by ``store_code_graph`` in this run.
        index (scip_pb2.Index | None): SCIP index; ``None`` degrades to same-file resolution.

    Returns:
        dict[str, int]: Counts per role and detector; empty when the API map failed.
    """

    try:
        return build_api_map_for_project(project_id, project_node_uid, file_uids, index)
    except Exception:
        logger.exception("API map failed for project_id=%d", project_id)
        return {}


async def build_embeddings(
    project_id: int,
    file_roots: list[UASTNode],
    local_path: Path,
    root_dir: str,
    repo_id: int,
    workspace_id: int,
) -> dict[str, Any]:
    """Generates vector embeddings for UAST nodes and upserts to Qdrant Vector DB.

    Args:
        project_id (int): Target project ID.
        file_roots (list[UASTNode]): List of parsed root UAST nodes for each file in project.
        local_path (Path): Path to branch source code directory.
        root_dir (str): Sub-directory root path inside branch.
        repo_id (int): Target repository ID.
        workspace_id (int): Target workspace ID.

    Returns:
        dict[str, Any]: Embedding stage completion status and point count.
    """
    project_root = local_path / root_dir
    logger.info(
        "Building embeddings for project_id=%d (%d files) at %s",
        project_id,
        len(file_roots),
        project_root,
    )

    candidate_tuples: list[tuple[UASTNode, UASTNode, Path]] = []
    for root_node in file_roots:
        file_path_str = getattr(root_node, "file_path", None) or ""
        file_path = project_root / file_path_str if file_path_str else project_root

        summarizable_nodes = extract_summarizable_nodes(root_node)
        for target_node in summarizable_nodes:
            candidate_tuples.append((root_node, target_node, file_path))

    if not candidate_tuples:
        logger.info("No summarizable nodes found for project_id=%d", project_id)
        return {"status": "vector_embedded", "qdrant_points": 0}

    embedder = get_embeder()
    embedded_batches: list[list[EnrichedNodeData]] = await asyncio.to_thread(
        embedding_uast_batch,
        workspace_id=workspace_id,
        repo_id=repo_id,
        candidate_tuples=candidate_tuples,
        embedder=embedder,
        enricher=get_code_enricher(),
        vector_store=QdrantVectorStore(),
        batch_size=50,
        vector_cache=get_vector_cache(embedder),
    )

    flattened_items = [
        item
        for batch in embedded_batches
        for item in batch
        if getattr(item, "summary", None)
    ]
    if flattened_items:
        logger.info(
            "Updating %d node summaries in Neo4j for project_id=%d",
            len(flattened_items),
            project_id,
        )
        await asyncio.to_thread(_update_neo4j_node_summaries, flattened_items)

    total_points = sum(len(b) for b in embedded_batches)
    logger.info(
        "Embeddings done: upserted %d vector points to Qdrant for project_id=%d",
        total_points,
        project_id,
    )
    return {"status": "vector_embedded", "qdrant_points": total_points}


def _update_neo4j_node_summaries(items: list[Any], batch_size: int = 1000) -> None:
    """Updates the summary property of UAST nodes in Neo4j in batches.

    Args:
        items (list[Any]): List of EnrichedNodeData items with summaries.
        batch_size (int, optional): Number of items per Cypher query. Defaults to 1000.
    """
    from neomodel import db

    batch_payload = [
        {"node_id": item.node_id, "summary": item.summary}
        for item in items
        if getattr(item, "summary", None)
    ]
    if not batch_payload:
        return

    query = """
    UNWIND $batch AS item
    MATCH (n:Node {uid: item.node_id})
    SET n.summary = item.summary
    """
    total = len(batch_payload)
    for i in range(0, total, batch_size):
        chunk = batch_payload[i : i + batch_size]
        db.cypher_query(query, {"batch": chunk})
        logger.info(
            "Updated %d/%d node summaries in Neo4j",
            min(i + batch_size, total),
            total,
        )


def sanitize_error_message(msg: str) -> str:
    """Sanitizes error messages to prevent leaking credentials or internal IDs.

    Args:
        msg (str): Raw error string.

    Returns:
        str: Sanitized error string safe for client display.
    """
    cleaned = re.sub(r"(ghs_[a-zA-Z0-9_]+|Bearer\s+[a-zA-Z0-9_\-\.]+)", "***", msg)
    cleaned = re.sub(r"://[^@\s]+@", "://***@", cleaned)
    cleaned = re.sub(r"/installations/\d+", "/installations/***", cleaned)
    return cleaned


async def finalize(job: IndexingJob, projects: list[Project], db: AsyncSession) -> None:
    """Mark every project indexed at the job's commit, and the job SUCCESS.

    Args:
        job (IndexingJob): The job being run.
        projects (list[Project]): Projects of the job's repository.
        db (AsyncSession): Database session, committed.
    """

    for project in projects:
        project.indexed_commit_sha = job.commit_sha
    job.status = IndexingJobStatus.SUCCESS
    job.progress_pct = PROGRESS_PCT["finalize"]
    job.error_message = None
    await db.commit()


async def _fail_builds(job_id: int, builds: dict[int, int]) -> None:
    """Mark the job's graphs ``failed``; a failure here is logged, never raised."""

    if not builds:
        return
    try:
        await asyncio.to_thread(fail_project_builds, builds.values())
    except Exception:
        logger.exception("IndexingJob %d: cannot mark graphs %s failed", job_id, builds)


async def _start_step(job: IndexingJob, db: AsyncSession, step: str) -> None:
    """Record that ``step`` started: ``progress_pct`` from ``PROGRESS_PCT``, committed."""

    logger.info("IndexingJob %d: %s", job.id, step)
    job.progress_pct = PROGRESS_PCT[step]
    await db.commit()


async def execute_repository_indexing_pipeline(job_id: int, db: AsyncSession) -> None:
    """Executes the complete indexing pipeline of one IndexingJob.

    Indexes every project of the job's repository at ``job.commit_sha``, step after step
    (see the module docstring). The job is SUCCESS or FAILED at the end; on SUCCESS each
    project's ``indexed_commit_sha`` is set to the job's commit. Blocking steps run in a
    worker thread.

    Args:
        job_id (int): IndexingJob ID.
        db (AsyncSession): Database session.
    """
    job = await db.get(IndexingJob, job_id)
    if job is None:
        logger.error("IndexingJob %d not found.", job_id)
        return
    repo = await db.get(Repository, job.repo_id)
    if repo is None:
        logger.error("Repository %d of IndexingJob %d not found.", job.repo_id, job_id)
        return
    repo_id = repo.id
    job_commit_sha = job.commit_sha
    builds: dict[int, int] = {}
    """Postgres project ID -> ``uid`` of the job's temporary ``ProjectNodeModel``."""

    try:
        await _start_step(job, db, "checkout_source")
        await asyncio.to_thread(ensure_neo4j_schema)
        local_path = await checkout_source(repo=repo, commit_sha=job.commit_sha, db=db)

        projects = list(
            await db.scalars(select(Project).where(Project.repo_id == repo.id))
        )
        if not projects:
            logger.info(
                "IndexingJob %d: repository %d has no project.", job_id, repo_id
            )

        for p in projects:
            builds[p.id] = await asyncio.to_thread(
                start_project_build, p.id, job_id, job_commit_sha
            )

        await _start_step(job, db, "store_code_graph")
        file_uids: dict[int, dict[str, str]] = {}
        file_roots: dict[int, list[UASTNode]] = {}
        for p in projects:
            file_uids[p.id], file_roots[p.id] = await asyncio.to_thread(
                store_code_graph, builds[p.id], local_path / p.path
            )

        await _start_step(job, db, "analyze_code")
        for p in projects:
            index = await asyncio.to_thread(
                run_scip_indexer, str(p.language), local_path / p.path
            )
            await asyncio.to_thread(build_call_graph, p.id, file_uids[p.id], index)
            await asyncio.to_thread(
                build_api_map, p.id, builds[p.id], file_uids[p.id], index
            )

        await _start_step(job, db, "build_embeddings")
        for p in projects:
            await build_embeddings(
                project_id=p.id,
                file_roots=file_roots[p.id],
                local_path=local_path,
                root_dir=p.path,
                repo_id=repo_id,
                workspace_id=repo.workspace_id,
            )

        await _start_step(job, db, "publish_project_builds")
        await asyncio.to_thread(publish_project_builds, builds)

        await finalize(job, projects, db)
        logger.info(
            "IndexingJob %d for repo_id=%d (commit %s) completed successfully.",
            job_id,
            repo_id,
            job_commit_sha,
        )

    except Exception as exc:
        logger.exception("IndexingJob %d failed: %s", job_id, exc)
        await _fail_builds(job_id, builds)
        await db.rollback()
        failed_job = await db.get(IndexingJob, job_id)
        if failed_job is None:
            return
        failed_job.status = IndexingJobStatus.FAILED
        failed_job.error_message = sanitize_error_message(str(exc))
        await db.commit()

    await _index_new_head_if_needed(repo_id, job_commit_sha, db)


async def _index_new_head_if_needed(
    repo_id: int, indexed_commit_sha: str, db: AsyncSession
) -> None:
    """Start a job for the repository head if it moved while the last job ran.

    Only for repositories with ``auto_index``: GitHub push events that arrive
    during a job update ``head_commit_sha`` but cannot start a second job. A
    failed job is never retried here, since the head did not move.

    Args:
        repo_id (int): Repository ID.
        indexed_commit_sha (str): Commit of the job that just ended.
        db (AsyncSession): Database session.
    """
    from app.services.indexing_service import (
        IndexingRejectedError,
        enqueue_repository_index,
    )

    repo = await db.get(Repository, repo_id, populate_existing=True)
    if (
        repo is None
        or not repo.auto_index
        or repo.head_commit_sha == indexed_commit_sha
    ):
        return
    try:
        job = await enqueue_repository_index(db, repo)
    except IndexingRejectedError as exc:
        logger.info("No follow-up indexing for repo_id=%d: %s", repo_id, exc.reason)
    else:
        logger.info(
            "Head of repo_id=%d moved; started IndexingJob %d for commit %s.",
            repo_id,
            job.id,
            job.commit_sha,
        )


@shared_task(name="index_repository_task")
def index_repository_task(job_id: int) -> None:
    """Celery background task wrapper for executing the repository indexing pipeline.

    Args:
        job_id (int): IndexingJob ID.
    """
    logger.info("Celery worker received index_repository_task(job_id=%d)", job_id)

    async def _runner() -> None:
        try:
            await database.engine.dispose()
            async with database.async_session_factory() as session:
                await execute_repository_indexing_pipeline(job_id, session)
        finally:
            await database.engine.dispose()

    asyncio.run(_runner())
