import logging
from typing import Any, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from app.api.response import APIResponse, build_error_docs, ResponseSuccessSchema
from app.core import ErrorCode
from app.api.deps import CurrentAgent

from app.api.deps import CodeRetrieverDep, DBSession, GraphServiceDep
from app.core import (
    AppException,
)
from app.engine.graph.model import FileNodeModel, UASTNodeModel
from app.engine.graph.service import GraphService, _line
from app.integrations.embedding import EmbeddingError
from app.retrieval.retriever import CodeRetriever
from app.services.access_control import (
    assert_file_access,
    assert_node_access,
    assert_project_access,
    resolve_accessible_project_ids,
    resolve_workspace_project_ids,
    resolve_workspace_project_repo_map,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/graph", tags=["Graph Query"])


class FileInfo(BaseModel):
    id: str
    path: str


class FileStructureNode(BaseModel):
    """Compact AST outline node for a class, method, or function."""

    id: str
    type: str | None = None
    signature: str | None = None
    start_row: int | None = None
    end_row: int | None = None
    children: list["FileStructureNode"] | None = None


class FileStructureResult(BaseModel):
    """Compact AST outline for a resolved file."""

    file_id: str
    file_path: str
    matched_by: str | None = None
    matched_symbol: str | None = None
    structure: list[FileStructureNode] = Field(default_factory=list)


class SymbolCodeInfo(BaseModel):
    """Target symbol metadata and raw source code for 1-level graph lookups."""

    node_id: str
    repository_id: int | None = None
    file_path: str | None = None
    name: str | None = None
    start_row: int | None = None
    end_row: int | None = None
    api_endpoints: list[str] | None = None
    raw_code: str | None = None


class CallerItem(BaseModel):
    """Direct (1-level) caller of a target symbol.

    Callers with ``caller_count > 0`` or API endpoint handlers (``api_endpoints``)
    include ``raw_code`` so the agent can judge level-2 propagation or inspect route
    handling; non-API leaf callers (``caller_count == 0``) omit ``raw_code`` and
    provide ``summary`` (summary/docstring/signature) instead.
    ``repository_id`` is populated only when it differs from ``target.repository_id``.
    """

    node_id: str
    repository_id: int | None = None
    file_path: str | None = None
    name: str | None = None
    start_row: int | None = None
    end_row: int | None = None
    call_lines: list[int] | None = None
    caller_count: int = 0
    api_endpoints: list[str] | None = None
    summary: str | None = None
    raw_code: str | None = None


class GetCallersResponse(BaseModel):
    """Response payload for the 1-level ``get_callers`` endpoint."""

    workspace_id: int
    target: SymbolCodeInfo
    total_callers: int = 0
    callers: list[CallerItem] = Field(default_factory=list)


class CalleeItem(BaseModel):
    """Direct (1-level) callee of a target symbol with its raw source code.

    ``repository_id`` is populated only when it differs from ``target.repository_id``.
    """

    node_id: str
    repository_id: int | None = None
    file_path: str | None = None
    name: str | None = None
    start_row: int | None = None
    end_row: int | None = None
    call_lines: list[int] | None = None
    callee_count: int = 0
    api_endpoints: list[str] | None = None
    raw_code: str = ""


class GetCalleesResponse(BaseModel):
    """Response payload for the 1-level ``get_callees`` endpoint."""

    workspace_id: int
    target: SymbolCodeInfo
    total_callees: int = 0
    callees: list[CalleeItem] = Field(default_factory=list)


class HierarchyTargetInfo(BaseModel):
    """Minimal target metadata for ``get_call_hierarchy``."""

    node_id: str
    name: str | None = None
    repository_id: int | None = None
    file: str | None = None
    api_endpoints: list[str] | None = None
    summary: str | None = None


class HierarchyNode(BaseModel):
    """Minimal node metadata in a multi-level call hierarchy tree."""

    node_id: str
    name: str | None = None
    repository_id: int | None = None
    file: str | None = None
    call_lines: list[int] | None = None
    api_endpoints: list[str] | None = None
    summary: str | None = None
    seen_above: bool | None = None
    children: list["HierarchyNode"] | None = None


class HierarchyBranch(BaseModel):
    """One direction (incoming or outgoing) of a multi-level call hierarchy."""

    total_nodes: int = 0
    truncated: bool = False
    tree: list[HierarchyNode] = Field(default_factory=list)


class GetCallHierarchyResponse(BaseModel):
    """Response payload for the multi-level ``get_call_hierarchy`` endpoint."""

    workspace_id: int
    direction: Literal["both", "incoming", "outgoing"]
    depth: int
    target: HierarchyTargetInfo
    incoming: HierarchyBranch | None = None
    outgoing: HierarchyBranch | None = None


def _format_file_loc(file_path: str | None, start_row: int | None) -> str | None:
    """Format a compact ``path:line`` location string for hierarchy metadata."""
    if not file_path:
        return None
    if start_row is not None:
        return f"{file_path}:{start_row}"
    return file_path


def _slice_file_lines(
    content: str,
    line_start: int | None,
    line_end: int | None,
) -> str:
    """Slice text content to an optional 1-based inclusive line range.

    Args:
        content (str): Full file text content.
        line_start (int | None): Optional 1-based start line (inclusive).
        line_end (int | None): Optional 1-based end line (inclusive).

    Returns:
        str: Sliced lines joined by newlines, or the original content when
            neither bound is provided.
    """
    if line_start is None and line_end is None:
        return content
    lines = content.splitlines()
    start_idx = max(0, (line_start or 1) - 1)
    end_idx = line_end if line_end is not None else len(lines)
    if end_idx < start_idx:
        return ""
    return "\n".join(lines[start_idx:end_idx])


def _to_hierarchy_node(
    raw: dict[str, Any],
    project_to_repo: dict[int, int],
    target_repo_id: int | None = None,
) -> HierarchyNode:
    """Convert a raw hierarchy tree node dictionary into a ``HierarchyNode``."""
    project_id = raw.get("project_id")
    node_repo_id = (
        project_to_repo.get(int(project_id)) if project_id is not None else None
    )
    children = [
        _to_hierarchy_node(child, project_to_repo, target_repo_id)
        for child in raw.get("children", [])
    ]
    api_endpoints = raw.get("api_endpoints") or None
    return HierarchyNode(
        node_id=str(raw["node_id"]),
        name=raw.get("name"),
        repository_id=(node_repo_id if node_repo_id != target_repo_id else None),
        file=_format_file_loc(raw.get("file_path"), raw.get("start_row")),
        call_lines=raw.get("call_lines") or None,
        api_endpoints=api_endpoints,
        summary=raw.get("summary"),
        seen_above=True if raw.get("seen_above") else None,
        children=children or None,
    )


def _file_matches_query(file_node: FileNodeModel | None, file_query: str) -> bool:
    """Check whether a FileNodeModel matches a user-supplied file name or path query.

    Args:
        file_node (FileNodeModel | None): Candidate file node.
        file_query (str): File name, relative path, or file UID.

    Returns:
        bool: True if ``file_node`` matches ``file_query``, False otherwise.
    """
    if file_node is None:
        return False
    clean_query = file_query.strip().lstrip("/")
    if not clean_query:
        return True
    rel_path = file_node.relative_path or ""
    name = file_node.name or ""
    lower_q = clean_query.lower()
    lower_rel = rel_path.lower()
    lower_name = name.lower()
    return (
        file_node.uid == clean_query
        or lower_rel == lower_q
        or lower_name == lower_q
        or lower_rel.endswith("/" + lower_q)
        or lower_q.endswith("/" + lower_rel)
    )


async def _resolve_target_symbol(
    db: DBSession,
    user: CurrentAgent,
    symbol: str | None,
    node_id: str | None,
    file: str | None,
    project_ids: list[int],
    workspace_id: int | None,
    graph_service: GraphService,
    code_retriever: CodeRetriever,
) -> tuple[UASTNodeModel, FileNodeModel | None]:
    if node_id:
        return await assert_node_access(
            db=db,
            user=user,
            graph_service=graph_service,
            node_id=node_id,
            allowed_project_ids=project_ids,
        )

    if not symbol:
        raise AppException(
            ErrorCode.RESOURCE_NOT_FOUND,
            message="Either 'symbol' or 'node_id' must be provided.",
        )

    if not project_ids:
        raise AppException(
            ErrorCode.RESOURCE_NOT_FOUND,
            message=f"Symbol '{symbol}' could not be resolved in the requested scope.",
        )

    # 1. Search Neo4j definitions strictly within authorized project_ids
    defs = graph_service.find_symbol_definitions(
        symbol=symbol,
        file_query=file,
        project_ids=project_ids,
        limit=5,
    )
    if defs:
        return defs[0][0], defs[0][1]

    # 2. Fallback to vector search, filtered by workspace_id and verified against project_ids
    #    (and strictly honoring ``file`` when the caller supplied one)
    try:
        hits = code_retriever.retrieve(
            query=f"{symbol} {file}" if file else symbol,
            top_k=15 if file else 5,
            workspace_id=workspace_id,
        )
    except (EmbeddingError, ConnectionError, RuntimeError, ValueError) as exc:
        logger.warning(
            "Vector retrieval fallback failed for symbol '%s': %s", symbol, exc
        )
        hits = []

    allowed_set = set(project_ids)
    for hit in hits:
        if not hit.node_id:
            continue
        hit_project_id = graph_service.get_node_project_id(hit.node_id)
        if hit_project_id is None or hit_project_id not in allowed_set:
            continue
        try:
            target_node = graph_service.get_uast_node(hit.node_id)
            file_node = None
            if target_node.file_node_uid:
                try:
                    file_node = graph_service.get_file_node(target_node.file_node_uid)
                except AppException:
                    pass
            if file and not _file_matches_query(file_node, file):
                continue
            return target_node, file_node
        except AppException:
            continue

    detail = (
        f"Symbol '{symbol}' could not be resolved in file '{file}'."
        if file
        else f"Symbol '{symbol}' could not be resolved."
    )
    raise AppException(
        ErrorCode.RESOURCE_NOT_FOUND,
        message=detail,
    )


class NodeInfo(BaseModel):
    id: str
    name: str | None
    file_id: str | None


class UastNodeSchema(BaseModel):
    id: str
    name: str | None = None
    file_id: str
    start_byte: int
    end_byte: int
    start_point: tuple[int, int]
    end_point: tuple[int, int]
    signature: str | None = None
    summary: str | None = None
    docstring: str | None = None


@router.get(
    "/projects/{project_id}/files",
    summary="Get files in project",
    response_model=ResponseSuccessSchema[list[FileInfo]],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
    ),
)
async def get_files(
    project_id: int,
    graph_service: GraphServiceDep,
    db: DBSession,
    user: CurrentAgent,
    include_tests: bool = Query(
        default=False,
        description="Include test files when True (default False).",
    ),
    path_prefix: str | None = Query(
        default=None,
        description="Optional path prefix or substring filter.",
    ),
) -> APIResponse:
    await assert_project_access(db, user, project_id)
    res = [
        FileInfo(path=_[0], id=_[1])
        for _ in graph_service.list_files_in_projects(
            project_id,
            include_tests=include_tests,
            path_prefix=path_prefix,
        )
    ]
    return APIResponse.ok(res)


@router.get(
    "/projects/{project_id}/unused-nodes",
    summary="Find unused functions, methods and classes in project",
    response_model=ResponseSuccessSchema[list[dict]],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
    ),
)
async def get_unused_nodes_in_project(
    project_id: int,
    graph_service: GraphServiceDep,
    db: DBSession,
    user: CurrentAgent,
) -> APIResponse:
    await assert_project_access(db, user, project_id)
    res = graph_service.get_unused_nodes_in_project(project_id)
    return APIResponse.ok(res)


@router.get(
    "/files/structure",
    summary="Resolve and get rich structure of files by name, path, function name, or ID",
    response_model=ResponseSuccessSchema[list[FileStructureResult]],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
    ),
)
async def resolve_file_structure(
    graph_service: GraphServiceDep,
    code_retriever: CodeRetrieverDep,
    db: DBSession,
    user: CurrentAgent,
    file: str | None = None,
    file_id: str | None = None,
    repository_id: int | None = None,
    workspace_id: int | None = None,
    project_id: int | None = None,
) -> APIResponse:
    query = file or file_id
    if not query:
        raise AppException(
            ErrorCode.RESOURCE_NOT_FOUND,
            message="Either 'file' or 'file_id' query parameter must be provided.",
        )

    # 1. Authorize and resolve project_ids strictly within accessible workspaces
    project_ids = await resolve_accessible_project_ids(
        db=db,
        user=user,
        workspace_id=workspace_id,
        repository_id=repository_id,
        project_id=project_id,
    )
    if not project_ids:
        return APIResponse.ok([])

    matched_results: list[FileStructureResult] = []

    # 2. Case 1 & Case 3: Try path/name/ID matching in Neo4j
    file_nodes = graph_service.find_files_by_path(
        query=query, project_ids=project_ids, limit=3
    )

    if file_nodes:
        for f_node in file_nodes:
            structure = [
                FileStructureNode(**node_data)
                for node_data in graph_service.get_file_structure(f_node.uid)
            ]
            matched_results.append(
                FileStructureResult(
                    file_id=f_node.uid,
                    file_path=f_node.relative_path or f_node.name,
                    structure=structure,
                )
            )
        return APIResponse.ok(
            [item.model_dump(exclude_none=True) for item in matched_results]
        )

    # 3. Case 2: No file matched by path -> Fallback to semantic vector search
    try:
        hits = code_retriever.retrieve(
            query=query,
            top_k=5,
            workspace_id=workspace_id,
        )
    except (EmbeddingError, ConnectionError, RuntimeError, ValueError) as exc:
        logger.warning("Vector retrieval fallback failed for '%s': %s", query, exc)
        hits = []

    allowed_set = set(project_ids)
    seen_file_ids: set[str] = set()
    for hit in hits:
        if not hit.node_id:
            continue
        try:
            uast_node = graph_service.get_uast_node(hit.node_id)
        except AppException:
            continue

        if uast_node.file_node_uid and uast_node.file_node_uid not in seen_file_ids:
            seen_file_ids.add(uast_node.file_node_uid)
            f_project_id = graph_service.get_file_project_id(uast_node.file_node_uid)
            if f_project_id is None or f_project_id not in allowed_set:
                continue
            try:
                f_node = graph_service.get_file_node(uast_node.file_node_uid)
            except AppException:
                continue

            structure = [
                FileStructureNode(**node_data)
                for node_data in graph_service.get_file_structure(f_node.uid)
            ]
            matched_results.append(
                FileStructureResult(
                    file_id=f_node.uid,
                    file_path=f_node.relative_path or f_node.name,
                    matched_by="semantic_search",
                    matched_symbol=hit.name,
                    structure=structure,
                )
            )
            if len(matched_results) >= 2:
                break

    return APIResponse.ok(
        [item.model_dump(exclude_none=True) for item in matched_results]
    )


@router.get(
    "/files/{file_id}/structure",
    response_model=ResponseSuccessSchema[list[FileStructureNode]],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
    ),
)
async def get_file_structure(
    file_id: str,
    graph_service: GraphServiceDep,
    db: DBSession,
    user: CurrentAgent,
) -> APIResponse:
    await assert_file_access(db, user, graph_service, file_id)
    res = [
        FileStructureNode(**node_data).model_dump(exclude_none=True)
        for node_data in graph_service.get_file_structure(file_id)
    ]
    return APIResponse.ok(res)


@router.get(
    "/files/content",
    summary="Get contents of file by path, name, or ID",
    response_model=ResponseSuccessSchema[str | None],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
    ),
)
async def resolve_file_content(
    graph_service: GraphServiceDep,
    db: DBSession,
    user: CurrentAgent,
    file: str | None = None,
    file_id: str | None = None,
    line_start: int | None = Query(
        default=None, ge=1, description="Optional 1-based start line (inclusive)."
    ),
    line_end: int | None = Query(
        default=None, ge=1, description="Optional 1-based end line (inclusive)."
    ),
    repository_id: int | None = None,
    workspace_id: int | None = None,
    project_id: int | None = None,
) -> APIResponse:
    query = file or file_id
    if not query:
        raise AppException(
            ErrorCode.RESOURCE_NOT_FOUND,
            message="Either 'file' or 'file_id' must be provided.",
        )

    project_ids = await resolve_accessible_project_ids(
        db=db,
        user=user,
        workspace_id=workspace_id,
        repository_id=repository_id,
        project_id=project_id,
    )
    file_nodes = graph_service.find_files_by_path(
        query=query, project_ids=project_ids, limit=1
    )
    if not file_nodes:
        raise AppException(
            ErrorCode.RESOURCE_NOT_FOUND,
            message=f"File '{query}' not found.",
        )

    content_bytes = graph_service.get_file_content(file_nodes[0].uid)
    content_str = (
        _slice_file_lines(
            content_bytes.decode("utf-8", errors="replace"),
            line_start=line_start,
            line_end=line_end,
        )
        if content_bytes is not None
        else None
    )
    return APIResponse.ok(content_str)


@router.get(
    "/files/{file_id}/content",
    summary="Get contents of file",
    response_model=ResponseSuccessSchema[str | None],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
    ),
)
async def get_file_contents(
    file_id: str,
    graph_service: GraphServiceDep,
    db: DBSession,
    user: CurrentAgent,
    line_start: int | None = Query(
        default=None, ge=1, description="Optional 1-based start line (inclusive)."
    ),
    line_end: int | None = Query(
        default=None, ge=1, description="Optional 1-based end line (inclusive)."
    ),
) -> APIResponse:
    await assert_file_access(db, user, graph_service, file_id)
    content_bytes = graph_service.get_file_content(file_id)
    content_str = (
        _slice_file_lines(
            content_bytes.decode("utf-8", errors="replace"),
            line_start=line_start,
            line_end=line_end,
        )
        if content_bytes is not None
        else None
    )
    return APIResponse.ok(content_str)


@router.get(
    "/files/{file_id}/unused-nodes",
    summary="Find unused functions, methods and classes in file",
    response_model=ResponseSuccessSchema[list[dict]],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
    ),
)
async def get_unused_nodes_in_file(
    file_id: str,
    graph_service: GraphServiceDep,
    db: DBSession,
    user: CurrentAgent,
) -> APIResponse:
    await assert_file_access(db, user, graph_service, file_id)
    res = graph_service.get_unused_nodes_in_file(file_id)
    return APIResponse.ok(res)


@router.get(
    "/nodes/callers",
    summary="Get direct (1-level) callers of a symbol or node with raw source code",
    response_model=ResponseSuccessSchema[GetCallersResponse],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
    ),
)
async def get_symbol_callers(
    graph_service: GraphServiceDep,
    code_retriever: CodeRetrieverDep,
    db: DBSession,
    user: CurrentAgent,
    workspace_id: int = Query(
        ...,
        ge=1,
        description="Workspace ID to scope caller lookup (required).",
    ),
    symbol: str | None = None,
    node_id: str | None = None,
    file: str | None = None,
    repository_id: int | None = None,
    project_id: int | None = None,
    include_tests: bool = Query(
        default=False,
        description="Include callers from test files when True (default False).",
    ),
    include_target_code: bool = Query(
        default=True,
        description="Include target symbol raw source code (set False if already known).",
    ),
) -> APIResponse:
    """Get direct (1-level, non-recursive) callers of a symbol with raw source code.

    Args:
        graph_service (GraphServiceDep): Graph service dependency.
        code_retriever (CodeRetrieverDep): Code retriever dependency.
        db (DBSession): Database session.
        user (CurrentAgent): Current authenticated agent.
        workspace_id (int): Mandatory workspace ID to verify access and restrict scope.
        symbol (str | None, optional): Symbol name. Defaults to None.
        node_id (str | None, optional): Direct node UID. Defaults to None.
        file (str | None, optional): File path or name filter. Defaults to None.
        repository_id (int | None, optional): Optional repository ID filter to narrow target lookup. Defaults to None.
        project_id (int | None, optional): Optional project ID filter to narrow target lookup. Defaults to None.

    Returns:
        APIResponse: Target symbol with raw code and its 1-level callers within the workspace.
    """
    project_to_repo = await resolve_workspace_project_repo_map(
        db=db,
        user=user,
        workspace_id=workspace_id,
    )
    workspace_project_ids = list(project_to_repo.keys())
    if repository_id is not None or project_id is not None:
        target_project_ids = await resolve_workspace_project_ids(
            db=db,
            user=user,
            workspace_id=workspace_id,
            repository_id=repository_id,
            project_id=project_id,
        )
    else:
        target_project_ids = workspace_project_ids

    target_node, file_node = await _resolve_target_symbol(
        db=db,
        user=user,
        symbol=symbol,
        node_id=node_id,
        file=file,
        project_ids=target_project_ids,
        workspace_id=workspace_id,
        graph_service=graph_service,
        code_retriever=code_retriever,
    )

    target_project_id = graph_service.get_node_project_id(target_node.uid)
    target_raw_code, raw_callers = graph_service.get_direct_callers(
        target_node=target_node,
        target_file=file_node,
        project_ids=workspace_project_ids,
        include_tests=include_tests,
        include_target_code=include_target_code,
    )

    target_api_endpoints = graph_service.get_node_api_endpoints(target_node.uid) or None
    target_repo_id = (
        project_to_repo.get(target_project_id)
        if target_project_id is not None
        else None
    )
    target_info = SymbolCodeInfo(
        node_id=target_node.uid,
        repository_id=target_repo_id,
        file_path=file_node.relative_path if file_node else None,
        name=target_node.name,
        start_row=_line(target_node.start_row),
        end_row=_line(target_node.end_row),
        api_endpoints=target_api_endpoints,
        raw_code=target_raw_code or None,
    )
    caller_items: list[CallerItem] = []
    for c in raw_callers:
        caller_repo_id = (
            project_to_repo.get(c["project_id"])
            if c.get("project_id") is not None
            else None
        )
        caller_items.append(
            CallerItem(
                node_id=c["node_id"],
                repository_id=(
                    caller_repo_id if caller_repo_id != target_repo_id else None
                ),
                file_path=c.get("file_path"),
                name=c.get("name"),
                start_row=c.get("start_row"),
                end_row=c.get("end_row"),
                call_lines=c.get("call_lines") or None,
                caller_count=c.get("caller_count", 0),
                api_endpoints=c.get("api_endpoints") or None,
                summary=c.get("summary"),
                raw_code=c.get("raw_code"),
            )
        )
    payload = GetCallersResponse(
        workspace_id=workspace_id,
        target=target_info,
        total_callers=len(caller_items),
        callers=caller_items,
    )
    return APIResponse.ok(payload.model_dump(exclude_none=True))


@router.get(
    "/nodes/callees",
    summary="Get direct (1-level) callees of a symbol or node with raw source code",
    response_model=ResponseSuccessSchema[GetCalleesResponse],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
    ),
)
async def get_symbol_callees(
    graph_service: GraphServiceDep,
    code_retriever: CodeRetrieverDep,
    db: DBSession,
    user: CurrentAgent,
    workspace_id: int = Query(
        ...,
        ge=1,
        description="Workspace ID to scope callee lookup (required).",
    ),
    symbol: str | None = None,
    node_id: str | None = None,
    file: str | None = None,
    repository_id: int | None = None,
    project_id: int | None = None,
    include_target_code: bool = Query(
        default=True,
        description="Include target symbol raw source code (set False if already known).",
    ),
) -> APIResponse:
    """Get direct (1-level, non-recursive) callees of a symbol with raw source code.

    Args:
        graph_service (GraphServiceDep): Graph service dependency.
        code_retriever (CodeRetrieverDep): Code retriever dependency.
        db (DBSession): Database session.
        user (CurrentAgent): Current authenticated agent.
        workspace_id (int): Mandatory workspace ID to verify access and restrict scope.
        symbol (str | None, optional): Symbol name. Defaults to None.
        node_id (str | None, optional): Direct node UID. Defaults to None.
        file (str | None, optional): File path or name filter. Defaults to None.
        repository_id (int | None, optional): Optional repository ID filter to narrow target lookup. Defaults to None.
        project_id (int | None, optional): Optional project ID filter to narrow target lookup. Defaults to None.

    Returns:
        APIResponse: Target symbol with raw code and its 1-level callees within the workspace.
    """
    project_to_repo = await resolve_workspace_project_repo_map(
        db=db,
        user=user,
        workspace_id=workspace_id,
    )
    workspace_project_ids = list(project_to_repo.keys())
    if repository_id is not None or project_id is not None:
        target_project_ids = await resolve_workspace_project_ids(
            db=db,
            user=user,
            workspace_id=workspace_id,
            repository_id=repository_id,
            project_id=project_id,
        )
    else:
        target_project_ids = workspace_project_ids

    target_node, file_node = await _resolve_target_symbol(
        db=db,
        user=user,
        symbol=symbol,
        node_id=node_id,
        file=file,
        project_ids=target_project_ids,
        workspace_id=workspace_id,
        graph_service=graph_service,
        code_retriever=code_retriever,
    )

    target_project_id = graph_service.get_node_project_id(target_node.uid)
    target_raw_code, raw_callees = graph_service.get_direct_callees(
        target_node=target_node,
        target_file=file_node,
        project_ids=workspace_project_ids,
        include_target_code=include_target_code,
    )

    target_api_endpoints = graph_service.get_node_api_endpoints(target_node.uid) or None
    target_repo_id = (
        project_to_repo.get(target_project_id)
        if target_project_id is not None
        else None
    )
    target_info = SymbolCodeInfo(
        node_id=target_node.uid,
        repository_id=target_repo_id,
        file_path=file_node.relative_path if file_node else None,
        name=target_node.name,
        start_row=_line(target_node.start_row),
        end_row=_line(target_node.end_row),
        api_endpoints=target_api_endpoints,
        raw_code=target_raw_code or None,
    )
    callee_items: list[CalleeItem] = []
    for c in raw_callees:
        callee_repo_id = (
            project_to_repo.get(c["project_id"])
            if c.get("project_id") is not None
            else None
        )
        callee_items.append(
            CalleeItem(
                node_id=c["node_id"],
                repository_id=(
                    callee_repo_id if callee_repo_id != target_repo_id else None
                ),
                file_path=c.get("file_path"),
                name=c.get("name"),
                start_row=c.get("start_row"),
                end_row=c.get("end_row"),
                call_lines=c.get("call_lines") or None,
                callee_count=c.get("callee_count", 0),
                api_endpoints=c.get("api_endpoints") or None,
                raw_code=c.get("raw_code", ""),
            )
        )
    payload = GetCalleesResponse(
        workspace_id=workspace_id,
        target=target_info,
        total_callees=len(callee_items),
        callees=callee_items,
    )
    return APIResponse.ok(payload.model_dump(exclude_none=True))


@router.get(
    "/nodes/call-hierarchy",
    summary="Get compact multi-level call hierarchy (incoming callers and outgoing callees)",
    response_model=ResponseSuccessSchema[GetCallHierarchyResponse],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
    ),
)
async def get_symbol_call_hierarchy(
    graph_service: GraphServiceDep,
    code_retriever: CodeRetrieverDep,
    db: DBSession,
    user: CurrentAgent,
    workspace_id: int = Query(
        ...,
        ge=1,
        description="Workspace ID to scope call hierarchy traversal (required).",
    ),
    symbol: str | None = None,
    node_id: str | None = None,
    file: str | None = None,
    repository_id: int | None = None,
    project_id: int | None = None,
    direction: Literal["both", "incoming", "outgoing"] = Query(
        "both",
        description="Traversal direction: 'both' (default), 'incoming' (callers), or 'outgoing' (callees).",
    ),
    depth: int = Query(
        3,
        ge=1,
        le=5,
        description="Maximum call levels to traverse per direction (default 3, max 5).",
    ),
    max_nodes: int = Query(
        30,
        ge=1,
        le=100,
        description="Maximum unique nodes collected per direction (default 30, max 100).",
    ),
    include_tests: bool = Query(
        default=False,
        description="Include test files in call hierarchy when True (default False).",
    ),
) -> APIResponse:
    """Retrieve a compact multi-level call hierarchy around a target symbol.

    Args:
        graph_service (GraphServiceDep): Graph service dependency.
        code_retriever (CodeRetrieverDep): Code retriever dependency.
        db (DBSession): Database session.
        user (CurrentAgent): Current authenticated agent.
        workspace_id (int): Mandatory workspace ID to verify access and restrict scope.
        symbol (str | None, optional): Target symbol name. Defaults to None.
        node_id (str | None, optional): Direct target node UID. Defaults to None.
        file (str | None, optional): File path or name filter. Defaults to None.
        repository_id (int | None, optional): Optional repository ID filter to narrow target lookup. Defaults to None.
        project_id (int | None, optional): Optional project ID filter to narrow target lookup. Defaults to None.
        direction (Literal["both", "incoming", "outgoing"], optional): Traversal direction. Defaults to "both".
        depth (int, optional): Maximum call levels to traverse. Defaults to 3.
        max_nodes (int, optional): Maximum unique nodes per direction. Defaults to 30.

    Returns:
        APIResponse: Compact multi-level incoming/outgoing hierarchy metadata.
    """
    project_to_repo = await resolve_workspace_project_repo_map(
        db=db,
        user=user,
        workspace_id=workspace_id,
    )
    workspace_project_ids = list(project_to_repo.keys())
    if repository_id is not None or project_id is not None:
        target_project_ids = await resolve_workspace_project_ids(
            db=db,
            user=user,
            workspace_id=workspace_id,
            repository_id=repository_id,
            project_id=project_id,
        )
    else:
        target_project_ids = workspace_project_ids

    target_node, file_node = await _resolve_target_symbol(
        db=db,
        user=user,
        symbol=symbol,
        node_id=node_id,
        file=file,
        project_ids=target_project_ids,
        workspace_id=workspace_id,
        graph_service=graph_service,
        code_retriever=code_retriever,
    )

    target_project_id = graph_service.get_node_project_id(target_node.uid)
    raw_hierarchy = graph_service.get_call_hierarchy(
        target_node=target_node,
        project_ids=workspace_project_ids,
        direction=direction,
        depth=depth,
        max_nodes=max_nodes,
        include_tests=include_tests,
    )

    target_repo_id = (
        project_to_repo.get(target_project_id)
        if target_project_id is not None
        else None
    )
    target_info = HierarchyTargetInfo(
        node_id=target_node.uid,
        name=target_node.name,
        repository_id=target_repo_id,
        file=_format_file_loc(
            file_node.relative_path if file_node else None,
            _line(target_node.start_row),
        ),
        api_endpoints=raw_hierarchy.get("target_api_endpoints") or None,
        summary=raw_hierarchy["target_summary"],
    )

    def _convert_branch(raw_branch: dict[str, Any] | None) -> HierarchyBranch | None:
        if raw_branch is None:
            return None
        return HierarchyBranch(
            total_nodes=int(raw_branch.get("total_nodes", 0)),
            truncated=bool(raw_branch.get("truncated", False)),
            tree=[
                _to_hierarchy_node(item, project_to_repo, target_repo_id)
                for item in raw_branch.get("tree", [])
            ],
        )

    payload = GetCallHierarchyResponse(
        workspace_id=workspace_id,
        direction=direction,
        depth=depth,
        target=target_info,
        incoming=_convert_branch(raw_hierarchy["incoming"]),
        outgoing=_convert_branch(raw_hierarchy["outgoing"]),
    )
    return APIResponse.ok(payload.model_dump(exclude_none=True))


@router.get(
    "/nodes/{node_id}",
    response_model=ResponseSuccessSchema[UastNodeSchema],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
    ),
)
async def get_node_info(
    node_id: str,
    graph_service: GraphServiceDep,
    db: DBSession,
    user: CurrentAgent,
) -> APIResponse:
    node, _ = await assert_node_access(db, user, graph_service, node_id)
    return APIResponse.ok(
        UastNodeSchema(
            id=node.uid,
            name=node.name,
            file_id=node.file_node_uid,
            start_byte=node.start_byte,
            end_byte=node.end_byte,
            start_point=(node.start_row, node.start_column),
            end_point=(node.end_row, node.end_column),
            signature=getattr(node, "signature", None),
            summary=getattr(node, "summary", None),
            docstring=node.docstring,
        )
    )


@router.get(
    "/nodes/{node_id}/content",
    summary="Get node's source code as string",
    response_model=ResponseSuccessSchema[str],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
    ),
)
async def get_node_content(
    node_id: str,
    graph_service: GraphServiceDep,
    db: DBSession,
    user: CurrentAgent,
) -> APIResponse:
    await assert_node_access(db, user, graph_service, node_id)
    res = graph_service.get_node_content(node_id)
    return APIResponse.ok(res)


@router.get(
    "/nodes/{node_id}/usages",
    response_model=ResponseSuccessSchema[list[str]],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
    ),
)
async def check_node_usages(
    node_id: str,
    graph_service: GraphServiceDep,
    db: DBSession,
    user: CurrentAgent,
) -> APIResponse:
    await assert_node_access(db, user, graph_service, node_id)
    res = graph_service.find_usage(node_id)
    return APIResponse.ok(res)


@router.get(
    "/nodes/{node_id}/callees",
    response_model=ResponseSuccessSchema[list[str]],
    responses=build_error_docs(
        ErrorCode.RESOURCE_NOT_FOUND,
        ErrorCode.FORBIDDEN,
        ErrorCode.UNAUTHORIZED,
    ),
)
async def get_node_callees(
    node_id: str,
    graph_service: GraphServiceDep,
    db: DBSession,
    user: CurrentAgent,
) -> APIResponse:
    await assert_node_access(db, user, graph_service, node_id)
    res = graph_service.find_callees(node_id)
    return APIResponse.ok(res)
