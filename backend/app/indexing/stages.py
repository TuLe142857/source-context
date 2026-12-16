"""Run checkout, parsing, graph construction, API detection and embedding."""

import asyncio
import logging
import secrets
from datetime import UTC, datetime
from itertools import chain
from pathlib import Path
from typing import Any

from neomodel import db as graph_db
from neomodel.exceptions import UniqueProperty
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.embedding.cache import get_vector_cache
from app.embedding.code_enricher import get_code_enricher
from app.embedding.embedding_pipeline import embed_candidates
from app.embedding.graph_nodes import graph_candidates
from app.engine.api_map import build_api_map_for_project
from app.engine.graph import build_call_graph_for_project, save_file_node
from app.engine.graph.files import StoredFile, iter_build_files
from app.engine.graph.model import ProjectNodeModel
from app.engine.languages import get_language_registry
from app.engine.parser import UnsupportedLanguageError
from app.engine.registry import LanguageRegistry
from app.engine.scip.proto import scip_pb2
from app.engine.scip.reader.index_reader import read_index
from app.infra.qdrant import QdrantVectorStore
from app.integrations.embedding import get_embeder
from app.model.repository import Repository
from app.repository_manager import RepositoryManager
from app.util.repository_path import repository_source_path

logger = logging.getLogger(__name__)


async def download_repository_source_stage(
    repo: Repository,
    commit_sha: str,
    db: AsyncSession,
) -> tuple[Path, str]:
    """Stage 1: Clones/updates the repository branch and checks out ``commit_sha``.

    Supports private repositories by resolving the owner's GitHub App installation ID.

    Args:
        repo (Repository): Repository (one branch) to download.
        commit_sha (str): Commit the indexing job targets.
        db (AsyncSession): Database session.

    Returns:
        tuple[Path, str]: Local storage Path and checked out commit SHA.
    """
    from app.repository_manager.resolver import resolve_repository_installation_id

    installation_id = await resolve_repository_installation_id(db=db, repo=repo)
    destination = repository_source_path(repo.id)

    logger.info(
        "Stage 1: Cloning/updating branch %s of repository %s at commit %s (installation_id=%s) to %s",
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
        "Stage 1 complete: Branch %s cloned to %s (commit: %s)",
        repo.branch_name,
        destination,
        metadata.commit_sha,
    )
    return destination, metadata.commit_sha


def new_root_uid(store: QdrantVectorStore, reserved: set[int]) -> int:
    """Allocate a negative signed 64-bit UID absent from both stores and this operation."""
    while True:
        uid = -1 - secrets.randbelow(2**63 - 1)
        if uid not in reserved and not ProjectNodeModel.nodes.filter(uid=uid) and not store.has_root(uid):
            reserved.add(uid)
            return uid


def start_build(project_id: int, job_id: int, commit_sha: str, path: str) -> ProjectNodeModel:
    """Create a fresh graph even when a force run reuses the SQL job."""
    store = QdrantVectorStore()
    reserved: set[int] = set()
    while True:
        root = ProjectNodeModel(
            uid=new_root_uid(store, reserved),
            indexing_job_id=job_id,
            commit_hash=commit_sha,
            relative_path=path,
            status="BUILDING",
            started_at=datetime.now(UTC),
        )
        try:
            root.save()
        except UniqueProperty:
            # Another worker claimed the same UID after our lookup.
            continue
        logger.info("Created graph for project=%d root=%d job=%d commit=%s", project_id, root.uid, job_id, commit_sha)
        return root


def fail_builds(roots: dict[int, ProjectNodeModel]) -> None:
    """Mark only unfinished graphs created by this invocation, even on a reused job."""
    if roots:
        graph_db.cypher_query(
            """
            UNWIND $uids AS uid
            MATCH (p:Project {uid: uid, status: 'BUILDING'})
            WHERE p.uid < 0
            SET p.status = 'FAILED', p.failed_at = $failed_at
            """,
            {"uids": [root.uid for root in roots.values()], "failed_at": datetime.now(UTC).timestamp()},
        )


def require_published(roots: dict[int, ProjectNodeModel]) -> None:
    """Never advance SQL for a build that has not become the active graph."""
    for project_id, root in roots.items():
        active = ProjectNodeModel.nodes.get_or_none(uid=project_id, status="ACTIVE")
        if active is None or active.element_id != root.element_id:
            raise RuntimeError(f"Graph {root.uid} for project {project_id} has not been published")


def _parse_file(
    registry: LanguageRegistry,
    root_uid: int,
    file: Path,
    path: str,
) -> StoredFile | None:
    """Keep the source, parser and both trees local to a single file."""
    try:
        spec, variant = registry.resolve_file(file.name)
    except UnsupportedLanguageError:
        return None

    limit = settings.git.scanner_max_file_size_bytes
    with file.open("rb") as stream:
        source = stream.read(limit + 1)
    if len(source) > limit:
        logger.warning("Skipping %s larger than %d bytes", path, limit)
        return None

    tree = variant.parser().parse(source)
    if tree.root_node.has_error:
        logger.warning("Syntax errors in %s, indexing recovered nodes", path)
    root = variant.converter().convert(tree, source, path)
    for detector in spec.detectors:
        detector.factory().collect_syntax(tree, root, path)
    return StoredFile.from_model(save_file_node(root, root_uid, source), root_uid)


async def parse_tree_sitter_ast_stage(
    root_uid: int,
    root_dir: str,
    local_path: Path,
) -> dict[str, StoredFile]:
    """Save supported files in traversal order, including empty source files."""
    checkout = local_path.resolve()
    project_root = (checkout / root_dir).resolve()
    if not project_root.is_relative_to(checkout) or not project_root.is_dir():
        raise ValueError(f"Invalid root path {project_root}")

    if root_uid >= 0:
        raise ValueError("Parsing requires a negative graph UID")

    files: dict[str, StoredFile] = {}
    registry = get_language_registry()
    for directory, dirs, names in project_root.walk():
        dirs[:] = sorted(
            name for name in dirs if not name.startswith(".") and name not in {"node_modules", "__pycache__", "venv"}
        )
        for name in sorted(names):
            file = directory / name
            if name.startswith(".") or not file.is_file():
                continue
            if file.is_symlink() and not file.resolve().is_relative_to(checkout):
                logger.warning("Skipping symlink outside checkout: %s", file)
                continue
            path = file.relative_to(project_root).as_posix()
            stored = _parse_file(registry, root_uid, file, path)
            if stored is not None:
                files[path] = stored

    logger.info("Parsed %d files for root %d", len(files), root_uid)
    return files


async def run_scip_and_build_graph_stage(
    project_id: int,
    root_dir: str,
    language: str,
    local_path: Path,
    files: dict[str, StoredFile],
    root_uid: int,
) -> dict[str, Any]:
    """Share a single SCIP symbol table between call graph and API detection."""
    if any(file.root_uid != root_uid for file in files.values()):
        raise ValueError("Files must belong to the target graph")
    sandbox = get_language_registry().get_sandbox(language)
    symbols = None
    if sandbox is None:
        logger.warning("No SCIP sandbox for %s, running API map without SCIP", language)
    else:
        relative = (local_path / root_dir).relative_to(settings.git.repository_workspace_root)
        index = scip_pb2.Index.FromString(sandbox.index(str(relative)))
        symbols = read_index(index, paths=files.keys())
        del index
        build_call_graph_for_project(root_uid, symbols, files)

    api_map = build_api_map_for_project(project_id, files, symbols, language=language, root_uid=root_uid)
    return {
        "status": "scip_graph_built",
        "language": language,
        "neo4j_nodes": 0,
        "api_map": api_map,
    }


async def build_vector_embeddings_stage(
    root: ProjectNodeModel,
    repo_id: int,
    workspace_id: int,
) -> dict[str, Any]:
    """Stream definitions into the vector store and write summaries per batch."""

    def embed() -> int:
        candidates = graph_candidates(iter_build_files(root.uid), workspace_id, repo_id)
        first = next(candidates, None)
        if first is None:
            return 0
        inputs = chain((first,), candidates)
        del first
        embedder = get_embeder()
        return embed_candidates(
            inputs,
            embedder=embedder,
            enricher=get_code_enricher(),
            vector_store=QdrantVectorStore(),
            root=root,
            vector_cache=get_vector_cache(embedder),
        )

    total = await asyncio.to_thread(embed)
    logger.info("Embedded %d points for root %d", total, root.uid)
    return {"status": "vector_embedded", "qdrant_points": total}
