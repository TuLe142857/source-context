import asyncio
from datetime import datetime, timezone
import logging
from pathlib import Path
import re
from typing import Any
from celery import shared_task  # type: ignore[import-untyped]

from sqlalchemy import delete, select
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
from app.engine.api_map import build_api_map_for_project, link_api_map
from app.engine.graph import build_call_graph_for_project, save_file_node
from app.engine.graph.model import ProjectNodeModel
from app.model.indexing_job import IndexingJob
from app.model.project import Project
from app.model.repo_profile import RepoProfile
from app.model.subrepo_profile import SubrepoProfile
from app.model.repository import Repository
from app.util.repository_path import repository_source_path
from app.engine.parser import UnsupportedLanguageError
from app.engine.parser.languages import get_language_registry
from app.engine.parser.uast import UASTNode
from app.repository_manager import (
    RepositoryManager,
    post_download_metadata_hook,
)
from app.repository_manager.profile_extractor import extract_subproject_profile
from app.engine.scip.proto import scip_pb2
from app.engine.scip.indexer.sandbox import get_scip_sandbox_registry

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


async def extract_repo_profile_stage(
    repo_id: int,
    destination: Path,
    commit_sha: str,
    session: AsyncSession | None = None,
) -> None:
    """Stage: Extracts and saves repository-level and subproject-level profiles.

    Runs in an isolated database transaction so that extracted profiles are committed
    and persisted even if subsequent indexing stages fail. Skips extraction if a
    repository profile already exists for this repository with the exact same commit SHA.

    Args:
        repo_id (int): Target repository ID.
        destination (Path): Local filesystem path where branch source is cloned.
        commit_sha (str): Commit SHA of the cloned branch.
        session (AsyncSession | None, optional): Optional database session. If None,
            a new session is created from database.async_session_factory() to ensure
            transaction isolation. Defaults to None.
    """
    if session is None:
        async with database.async_session_factory() as profile_session:
            await _run_profile_extraction(
                repo_id=repo_id,
                destination=destination,
                commit_sha=commit_sha,
                db=profile_session,
            )
    else:
        await _run_profile_extraction(
            repo_id=repo_id,
            destination=destination,
            commit_sha=commit_sha,
            db=session,
        )


async def _run_profile_extraction(
    repo_id: int,
    destination: Path,
    commit_sha: str,
    db: AsyncSession,
) -> None:
    """Internal helper to execute profile extraction and commit changes.

    Args:
        repo_id (int): Target repository ID.
        destination (Path): Cloned branch source directory.
        commit_sha (str): Commit SHA.
        db (AsyncSession): Dedicated session for this transaction.
    """
    repo = await db.get(Repository, repo_id)
    if repo is None:
        logger.warning(
            "Cannot extract repo profile: Repository with ID %d not found.", repo_id
        )
        return

    commit_sha_val = commit_sha or "HEAD"

    # Bước 1: Kiểm tra commit hash, nếu đã tồn tại bản ghi với cùng commit_sha thì bỏ qua
    profile_stmt = select(RepoProfile).where(RepoProfile.repository_id == repo.id)
    profile_res = await db.execute(profile_stmt)
    existing_profile = profile_res.scalar_one_or_none()

    if existing_profile is not None and existing_profile.commit_sha == commit_sha_val:
        logger.info(
            "Repo profile for repository %s (id=%d) with commit %s already exists. Skipping extraction.",
            repo.name,
            repo.id,
            commit_sha_val,
        )
        return

    # Lấy danh sách sub-projects user đã cấu hình cho branch này
    proj_stmt = select(Project).where(Project.repo_id == repo.id)
    branch_projects = list((await db.execute(proj_stmt)).scalars().all())
    subproj_tuples = [
        (
            p.path or ".",
            p.path or ".",
            p.language.value if hasattr(p.language, "value") else str(p.language),
        )
        for p in branch_projects
    ]

    post_download_metadata = post_download_metadata_hook(
        destination=destination,
        repository_url=repo.git_url,
        branch_name=repo.branch_name,
        commit_sha=commit_sha_val,
        subprojects=subproj_tuples,
    )
    logger.info("Hook xử lý sau khi tải repo hoàn tất: %s", post_download_metadata)

    # Lưu/cập nhật RepoProfile
    if existing_profile is not None:
        existing_profile.branch_name = repo.branch_name
        existing_profile.commit_sha = commit_sha_val
        existing_profile.primary_language = post_download_metadata.get(
            "primary_language", "unknown"
        )
        existing_profile.summary = post_download_metadata.get("summary")
        existing_profile.readme_content = post_download_metadata.get("readme_content")
        existing_profile.license_name = post_download_metadata.get("license_name")
        existing_profile.topics = post_download_metadata.get("topics", [])
        existing_profile.languages_breakdown = post_download_metadata.get(
            "languages_breakdown", {}
        )
        existing_profile.extra_info = post_download_metadata.get("extra_info", {}) or {}
        existing_profile.analyzed_at = datetime.now(timezone.utc)
        profile_record = existing_profile
    else:
        new_profile = RepoProfile(
            repository_id=repo.id,
            branch_name=repo.branch_name,
            commit_sha=commit_sha_val,
            primary_language=post_download_metadata.get("primary_language", "unknown"),
            summary=post_download_metadata.get("summary"),
            readme_content=post_download_metadata.get("readme_content"),
            license_name=post_download_metadata.get("license_name"),
            topics=post_download_metadata.get("topics", []),
            languages_breakdown=post_download_metadata.get("languages_breakdown", {}),
            extra_info=post_download_metadata.get("extra_info", {}) or {},
        )
        db.add(new_profile)
        await db.flush()
        profile_record = new_profile

    # Trích xuất và lưu SubrepoProfile cho từng sub-project của user
    if branch_projects:
        await db.execute(
            delete(SubrepoProfile).where(
                SubrepoProfile.repo_profile_id == profile_record.id
            )
        )
        for proj in branch_projects:
            proj_path = destination / proj.path
            lang_str = (
                proj.language.value
                if hasattr(proj.language, "value")
                else str(proj.language)
            )
            sub_res = extract_subproject_profile(
                local_dir=proj_path,
                language=lang_str,
                name=proj.path or ".",
                root_dir=proj.path or ".",
            )
            subrepo = SubrepoProfile(
                repo_profile_id=profile_record.id,
                project_id=proj.id,
                name=sub_res.name,
                root_dir=sub_res.root_dir,
                language=sub_res.language,
                project_type=sub_res.project_type,
                frameworks=sub_res.frameworks,
                tech_stack=sub_res.tech_stack,
                key_entrypoints=sub_res.key_entrypoints,
                directory_map=sub_res.directory_map,
                extra_info=sub_res.extra_info,
            )
            db.add(subrepo)

    await db.commit()
    logger.info(
        "Successfully saved RepoProfile and SubrepoProfiles for repository %s (id=%d, commit: %s)",
        repo.name,
        repo.id,
        commit_sha_val,
    )


async def parse_tree_sitter_ast_stage(
    project_id: int,
    root_dir: str,
    local_path: Path,
) -> list[UASTNode]:
    """
    Stage 2: Template handler for Tree-sitter AST parsing:
        - Parser files to uast-nodes
        - Saves to neo4j
    Args:
        project_id (int): Target project ID.
        root_dir (str): Sub-directory root path inside branch.
        local_path (Path): Path to branch source code directory.

    Returns:
        list[root_node], every root node is the root node of a files. root_node.path is relative from project.

    """

    project_root = local_path / root_dir

    if not (project_root.exists()) or not (project_root.is_dir()):
        raise ValueError(f"Invalid root path {str(project_root)}")

    logger.info(
        "Stage 2 (Template): Tree-sitter AST parsing for project_id=%d at %s. Source dir: %s",
        project_id,
        str(project_root),
        local_path,
    )

    files = [
        f
        for f in project_root.rglob("*")
        if f.is_file()
        and not any(
            part.startswith(".")
            or part in ("node_modules", "__pycache__", "venv", ".venv")
            for part in f.relative_to(project_root).parts
        )
    ]
    logger.info(
        "Start parsing source code of project: project_id= %d, project_root: %s, total files = %d",
        project_id,
        str(project_root),
        len(files),
    )

    # create ProjectNode in neo4j
    project_node_model: ProjectNodeModel | None = ProjectNodeModel.nodes.get_or_none(
        uid=project_id
    )

    if project_node_model is None:
        new_project_node_model = ProjectNodeModel(uid=project_id)
        new_project_node_model.save()

    results: list[UASTNode] = []
    lang_registry = get_language_registry()
    for file in files:
        try:
            parser = lang_registry.get_parser_for_file(file.name)
            converter = lang_registry.get_converter_for_file(file.name)

            file_content_bytes = file.read_bytes()

            logger.info(
                "Start parsing file. Filename= %s, path= %s",
                file.name,
                str(file.relative_to(project_root)),
            )
            ts_tree = parser.parse(file_content_bytes)
            uast_root_node = converter.convert(
                ts_tree, file_content_bytes, str(file.relative_to(project_root))
            )
            results.append(uast_root_node)

            logger.info("Parsing file %s completed", file.name)

            logger.info("Start saving nodes in file file %s to neo4j", file.name)
            save_file_node(uast_root_node, project_id, file_content_bytes)
            logger.info("Saving nodes in file %s to neo4j success", file.name)

        except UnsupportedLanguageError:
            logger.info(
                "Ignore file %s, because can't find language config for this file",
                file.name,
            )

    return results


async def run_scip_and_build_graph_stage(
    project_id: int,
    root_dir: str,
    language: str,
    local_path: Path,
    file_roots: list[UASTNode] | None = None,
) -> dict[str, Any]:
    """
    Stage 3: Combined template handler for running SCIP indexer & building Code Graph DB (Neo4j).

    - Index SCIP
    - Build call graph
    - Build API map (endpoints and calls); runs without SCIP too, with same-file resolution
    Args:
        project_id (int): Target project ID.
        root_dir (str): Sub-directory root path inside branch.
        language (str): Programming language target.
        local_path (Path): Path to branch source code directory.
        file_roots (list[UASTNode] | None): Stage-2 UAST roots of this run; the API map anchors
            on them, so stale File nodes of earlier runs are never used.

    Returns:
        dict[str, Any]: SCIP indexing and Code Graph construction result placeholder.
    """
    project_root = local_path / root_dir

    logger.info(
        "Stage 3 (Combined): SCIP indexing and Code Graph DB construction for project_id=%d (%s) at %s",
        project_id,
        language,
        project_root,
    )
    sandbox_registry = get_scip_sandbox_registry()
    sandbox = sandbox_registry.get_sandbox(language)
    index: scip_pb2.Index | None = None
    if sandbox is None:
        logger.warning(
            "No SCIP sandbox for language %s: call graph skipped, API map without SCIP",
            language,
        )
    else:
        project_root_relative = project_root.relative_to(
            settings.git.repository_workspace_root
        )
        logger.info("Start indexing scip")
        index_bytes = sandbox.index(str(project_root_relative))
        index = scip_pb2.Index()
        index.ParseFromString(index_bytes)
        logger.info(
            f"SCIP indexing successful, total documents = {len(index.documents)}"
        )

        logger.info("Start building call graph")
        build_call_graph_for_project(project_id, index, project_root)
        logger.info("Build call graph successful")

    api_map: dict[str, int] = {}
    try:
        logger.info("Start building API map")
        api_map = build_api_map_for_project(
            project_id, project_root, index=index, file_roots=file_roots
        )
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
    file_roots: list[UASTNode],
    local_path: Path,
    root_dir: str,
    repo_id: int,
    workspace_id: int,
) -> dict[str, Any]:
    """Stage 4: Generates vector embeddings for UAST nodes and upserts to Qdrant Vector DB.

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
        "Stage 4: Building Vector DB Embeddings for project_id=%d (%d files) at %s",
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
        "Stage 4 complete: Embedded and upserted %d vector points to Qdrant for project_id=%d",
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


async def execute_repository_indexing_pipeline(job_id: int, db: AsyncSession) -> None:
    """Executes the complete indexing pipeline of one IndexingJob.

    Indexes every project of the job's repository at ``job.commit_sha``. The job
    is SUCCESS or FAILED at the end; on SUCCESS each project's
    ``indexed_commit_sha`` is set to the job's commit.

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

    try:
        # Step 1: Download/Clone Branch Source
        job.progress_pct = 20
        await db.commit()

        from app.engine.graph.init_db import ensure_neo4j_schema

        await asyncio.to_thread(ensure_neo4j_schema)

        destination, commit_sha = await download_repository_source_stage(
            repo=repo, commit_sha=job.commit_sha, db=db
        )

        # Profile extraction stage: run in isolated transaction so it is persisted even if subsequent stages fail
        try:
            await extract_repo_profile_stage(
                repo_id=repo.id,
                destination=destination,
                commit_sha=commit_sha,
            )
        except Exception as profile_exc:
            logger.exception(
                "Profile extraction failed for repo_id=%d: %s",
                repo.id,
                profile_exc,
            )

        projects = list(
            await db.scalars(select(Project).where(Project.repo_id == repo.id))
        )

        if projects:
            # Step 2: Tree-sitter AST Parsing
            job.progress_pct = 40
            await db.commit()
            uast_parse_results: dict[int, list[UASTNode]] = {}
            for p in projects:
                uast_parse_results[p.id] = await parse_tree_sitter_ast_stage(
                    project_id=p.id, root_dir=p.path, local_path=destination
                )

            # Step 3: SCIP Indexing & Code Graph Building (Single Combined Stage)
            job.progress_pct = 70
            await db.commit()
            for p in projects:
                await run_scip_and_build_graph_stage(
                    p.id,
                    p.path,
                    str(p.language),
                    destination,
                    uast_parse_results.get(p.id),
                )

            # Step 3b: API links across every project of the workspace, other repositories included
            workspace_project_ids = list(
                await db.scalars(
                    select(Project.id)
                    .join(Repository, Project.repo_id == Repository.id)
                    .where(Repository.workspace_id == repo.workspace_id)
                )
            )
            link_workspace_api_map_stage(workspace_project_ids)

            # Step 4: Vector DB Embeddings Construction
            job.progress_pct = 90
            await db.commit()
            for p in projects:
                await build_vector_embeddings_stage(
                    project_id=p.id,
                    file_roots=uast_parse_results.get(p.id, []),
                    local_path=destination,
                    root_dir=p.path,
                    repo_id=repo.id,
                    workspace_id=repo.workspace_id,
                )

            for p in projects:
                p.indexed_commit_sha = job.commit_sha
        else:
            logger.info(
                "IndexingJob %d: repository %d has no project.", job_id, repo.id
            )

        job.status = IndexingJobStatus.SUCCESS
        job.progress_pct = 100
        job.error_message = None
        await db.commit()
        logger.info(
            "IndexingJob %d for repo_id=%d (commit %s) completed successfully.",
            job_id,
            repo.id,
            job.commit_sha,
        )

    except Exception as exc:
        logger.exception("IndexingJob %d failed: %s", job_id, exc)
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
