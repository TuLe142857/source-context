"""Run checkout, parsing, graph construction, API linking and embedding."""

import asyncio
import logging
from itertools import chain
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from tree_sitter import QueryError

from app.core.config import settings
from app.embedding.cache import get_vector_cache
from app.embedding.code_enricher import get_code_enricher
from app.embedding.embedding_pipeline import embed_candidates
from app.embedding.graph_nodes import graph_candidates
from app.engine.api_map import build_api_map_for_project, link_api_map
from app.engine.graph import build_call_graph_for_project, save_file_node
from app.engine.graph.files import StoredFile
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


def _parse_file(
    registry: LanguageRegistry,
    project_id: int,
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
        try:
            detector.factory().collect_syntax(tree, root, path)
        except QueryError:
            # Framework queries are optional. Keep the graph and text patterns usable.
            logger.exception("Could not collect %s syntax for %s", detector.key, path)
    return StoredFile.from_model(save_file_node(root, project_id, source))


async def parse_tree_sitter_ast_stage(
    project_id: int,
    root_dir: str,
    local_path: Path,
) -> dict[str, StoredFile]:
    """Save supported files in traversal order, including empty source files."""
    checkout = local_path.resolve()
    project_root = (checkout / root_dir).resolve()
    if not project_root.is_relative_to(checkout) or not project_root.is_dir():
        raise ValueError(f"Invalid root path {project_root}")

    if ProjectNodeModel.nodes.get_or_none(uid=project_id) is None:
        ProjectNodeModel(uid=project_id).save()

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
            stored = _parse_file(registry, project_id, file, path)
            if stored is not None:
                files[path] = stored

    logger.info("Parsed %d files for project %d", len(files), project_id)
    return files


async def run_scip_and_build_graph_stage(
    project_id: int,
    root_dir: str,
    language: str,
    local_path: Path,
    files: dict[str, StoredFile],
) -> dict[str, Any]:
    """Share a single SCIP symbol table between call graph and API detection."""
    sandbox = get_language_registry().get_sandbox(language)
    symbols = None
    if sandbox is None:
        logger.warning("No SCIP sandbox for %s, running API map without SCIP", language)
    else:
        relative = (local_path / root_dir).relative_to(settings.git.repository_workspace_root)
        index = scip_pb2.Index.FromString(sandbox.index(str(relative)))
        symbols = read_index(index, paths=files.keys())
        del index
        build_call_graph_for_project(project_id, symbols, files)

    api_map: dict[str, int] = {}
    try:
        logger.info("Start building API map")
        api_map = build_api_map_for_project(project_id, files, symbols)
    except Exception:
        # The API map is derived data: a failure must not fail the indexing job.
        logger.exception("API map failed for project_id=%d", project_id)

    return {
        "status": "scip_graph_built",
        "language": language,
        "neo4j_nodes": 0,
        "api_map": api_map,
    }


def link_workspace_api_map_stage(project_ids: list[int]) -> int:
    """
    Stage 3b: Link API calls to endpoints (RESOLVES_TO) across the projects of a workspace.

    Runs after every project of the branch went through stage 3: saving a project's API nodes
    drops the links other projects had to it, so the whole workspace is linked again.

    Returns:
        Number of links created; 0 when linking failed (logged, never raised).
    """
    try:
        return link_api_map(project_ids)
    except Exception:
        logger.exception("API linking failed for projects %s", project_ids)
        return 0


async def build_vector_embeddings_stage(
    project_id: int,
    files: dict[str, StoredFile],
    repo_id: int,
    workspace_id: int,
) -> dict[str, Any]:
    """Stream definitions into the vector store and write summaries per batch."""

    def embed() -> int:
        candidates = graph_candidates(files.values(), workspace_id, repo_id)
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
            vector_cache=get_vector_cache(embedder),
        )

    total = await asyncio.to_thread(embed)
    logger.info("Embedded %d points for project %d", total, project_id)
    return {"status": "vector_embedded", "qdrant_points": total}
