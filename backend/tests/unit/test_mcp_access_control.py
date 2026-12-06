"""Unit tests for workspace scoping and access control across MCP tools and services."""

from __future__ import annotations

import asyncio
import inspect
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, get_args
from unittest.mock import AsyncMock, MagicMock, patch

os.environ.setdefault("SOURCE_CONTEXT_GITHUB_APP_NAME", "test-app")
os.environ.setdefault("SOURCE_CONTEXT_GITHUB_APP_ID", "12345")

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.deps import CodeRetrieverDep, CurrentAgent, DBSession, GraphServiceDep
from app.api.mcp.api_map import get_project_calls, get_project_endpoints
from app.api.mcp.graph import (
    _resolve_target_symbol,
    analyze_symbol_impact,
    get_file_structure,
    get_files,
    get_node_info,
    router as graph_router,
)
from app.core import AppException, ErrorCode
from app.core.exceptions import register_exception_handlers
from app.engine.graph.service import GraphService
from app.services.access_control import assert_workspace_access
from app.services.general_service import GeneralService
from app.services.vector_service import VectorService


class _FakeScalarResult:
    def __init__(self, items: list[Any]) -> None:
        self._items = items

    def one_or_none(self) -> Any:
        return self._items[0] if self._items else None

    def first(self) -> Any:
        return self._items[0] if self._items else None

    def all(self) -> list[Any]:
        return list(self._items)


def _make_user(user_id: int = 1) -> Any:
    return SimpleNamespace(id=user_id, email=f"u{user_id}@test.local", is_active=True)


def _make_workspace(ws_id: int, owner_id: int) -> Any:
    return SimpleNamespace(id=ws_id, owner_id=owner_id, workspace_name=f"ws-{ws_id}")


# ---------------------------------------------------------------------------
# 1. Workspace access control helper
# ---------------------------------------------------------------------------


def test_assert_workspace_access_allows_owner() -> None:
    db = AsyncMock()
    ws = _make_workspace(10, owner_id=1)
    db.scalars = AsyncMock(return_value=_FakeScalarResult([ws]))

    res = asyncio.run(assert_workspace_access(db, _make_user(1), 10))
    assert res is ws


def test_assert_workspace_access_allows_member() -> None:
    db = AsyncMock()
    ws = _make_workspace(10, owner_id=99)
    db.scalars = AsyncMock(
        side_effect=[
            _FakeScalarResult([ws]),  # Workspace lookup
            _FakeScalarResult([2]),  # Member lookup
        ]
    )

    res = asyncio.run(assert_workspace_access(db, _make_user(2), 10))
    assert res is ws


def test_assert_workspace_access_denies_non_member() -> None:
    db = AsyncMock()
    ws = _make_workspace(10, owner_id=99)
    db.scalars = AsyncMock(
        side_effect=[
            _FakeScalarResult([ws]),
            _FakeScalarResult([]),
        ]
    )

    with pytest.raises(AppException) as exc_info:
        asyncio.run(assert_workspace_access(db, _make_user(2), 10))
    assert exc_info.value.error_code == ErrorCode.FORBIDDEN


def test_assert_workspace_access_not_found() -> None:
    db = AsyncMock()
    db.scalars = AsyncMock(return_value=_FakeScalarResult([]))

    with pytest.raises(AppException) as exc_info:
        asyncio.run(assert_workspace_access(db, _make_user(1), 999))
    assert exc_info.value.error_code == ErrorCode.RESOURCE_NOT_FOUND


# ---------------------------------------------------------------------------
# 2. GraphService empty project_ids=[] guard (prevents cross-workspace leak)
# ---------------------------------------------------------------------------


def test_graph_service_empty_project_ids_never_queries_neo4j() -> None:
    service = GraphService(s3_client=MagicMock())
    with patch("app.engine.graph.service.db.cypher_query") as mock_cypher:
        assert service.find_symbol_definitions("get_user", project_ids=[]) == []
        assert service.find_files_by_path("crud.py", project_ids=[]) == []
        assert service.get_rich_usages("node-1", project_ids=[]) == []
        assert service.get_rich_callees("node-1", project_ids=[]) == []
        mock_cypher.assert_not_called()


# ---------------------------------------------------------------------------
# 3. analyze_impact requires workspace_id (HTTP API & MCP tool)
# ---------------------------------------------------------------------------


def test_analyze_impact_http_requires_workspace_id() -> None:
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(graph_router, prefix="/mcp/v1")

    app.dependency_overrides[get_args(CurrentAgent)[1].dependency] = lambda: _make_user(
        1
    )
    app.dependency_overrides[get_args(DBSession)[1].dependency] = lambda: AsyncMock()
    app.dependency_overrides[get_args(GraphServiceDep)[1].dependency] = lambda: (
        MagicMock()
    )
    app.dependency_overrides[get_args(CodeRetrieverDep)[1].dependency] = lambda: (
        MagicMock()
    )

    client = TestClient(app)
    resp = client.get("/mcp/v1/graph/nodes/impact", params={"symbol": "get_user"})
    assert resp.status_code == 422


def test_mcp_tool_analyze_impact_requires_workspace_id() -> None:
    mcp_src = Path(__file__).resolve().parents[3] / "mcp" / "src"
    if str(mcp_src) not in sys.path:
        sys.path.insert(0, str(mcp_src))

    from source_context_mcp.tools.graph import register_tools

    registered: dict[str, Any] = {}

    class _CaptureMCP:
        def tool(self, *args: Any, **kwargs: Any) -> Any:
            def _dec(fn: Any) -> Any:
                registered[fn.__name__] = fn
                return fn

            return _dec

    register_tools(_CaptureMCP())  # type: ignore[arg-type]
    fn = registered["analyze_impact"]
    sig = inspect.signature(fn)
    assert "workspace_id" in sig.parameters
    assert sig.parameters["workspace_id"].default is inspect.Parameter.empty


# ---------------------------------------------------------------------------
# 4. analyze_symbol_impact & _resolve_target_symbol strict workspace isolation
# ---------------------------------------------------------------------------


def test_analyze_symbol_impact_blocks_unauthorized_workspace() -> None:
    graph_service = MagicMock(spec=GraphService)
    code_retriever = MagicMock()
    db = AsyncMock()
    user = _make_user(2)

    with patch(
        "app.api.mcp.graph.resolve_workspace_project_ids",
        new=AsyncMock(side_effect=AppException(ErrorCode.FORBIDDEN, "Access denied")),
    ):
        with pytest.raises(AppException) as exc_info:
            asyncio.run(
                analyze_symbol_impact(
                    graph_service=graph_service,
                    code_retriever=code_retriever,
                    db=db,
                    user=user,
                    workspace_id=10,
                    symbol="get_user",
                )
            )
    assert exc_info.value.error_code == ErrorCode.FORBIDDEN
    graph_service.find_symbol_definitions.assert_not_called()
    code_retriever.retrieve.assert_not_called()


def test_resolve_target_symbol_rejects_node_id_from_other_workspace() -> None:
    graph_service = MagicMock(spec=GraphService)
    graph_service.get_uast_node.return_value = SimpleNamespace(
        uid="node-other-ws", file_node_uid="file-other-ws"
    )
    graph_service.get_node_project_id.return_value = 999  # belongs to another workspace

    with pytest.raises(AppException) as exc_info:
        asyncio.run(
            _resolve_target_symbol(
                db=AsyncMock(),
                user=_make_user(1),
                symbol=None,
                node_id="node-other-ws",
                file=None,
                project_ids=[1, 2],
                workspace_id=10,
                graph_service=graph_service,
                code_retriever=MagicMock(),
            )
        )
    assert exc_info.value.error_code == ErrorCode.RESOURCE_NOT_FOUND


def test_resolve_target_symbol_filters_vector_hits_outside_workspace_projects() -> None:
    graph_service = MagicMock(spec=GraphService)
    graph_service.find_symbol_definitions.return_value = []
    # Vector hit belongs to project 999 (outside workspace projects [1, 2])
    graph_service.get_node_project_id.return_value = 999

    code_retriever = MagicMock()
    code_retriever.retrieve.return_value = [
        SimpleNamespace(node_id="node-other-ws", name="get_user")
    ]

    with pytest.raises(AppException) as exc_info:
        asyncio.run(
            _resolve_target_symbol(
                db=AsyncMock(),
                user=_make_user(1),
                symbol="get_user",
                node_id=None,
                file=None,
                project_ids=[1, 2],
                workspace_id=10,
                graph_service=graph_service,
                code_retriever=code_retriever,
            )
        )
    assert exc_info.value.error_code == ErrorCode.RESOURCE_NOT_FOUND
    graph_service.get_uast_node.assert_not_called()


def test_analyze_symbol_impact_scopes_usages_and_callees_to_workspace() -> None:
    target_node = SimpleNamespace(
        uid="node-1",
        name="get_user",
        kind="function",
        node_type="Function",
        signature="def get_user()",
        file_node_uid="file-1",
        start_row=10,
        end_row=20,
        docstring=None,
        summary=None,
    )
    file_node = SimpleNamespace(uid="file-1", relative_path="app/crud.py")

    graph_service = MagicMock(spec=GraphService)
    graph_service.find_symbol_definitions.return_value = [(target_node, file_node)]
    graph_service.get_rich_usages.return_value = []
    graph_service.get_rich_callees.return_value = []

    with patch(
        "app.api.mcp.graph.resolve_workspace_project_ids",
        new=AsyncMock(side_effect=[[1, 2, 3], [2]]),
    ):
        resp = asyncio.run(
            analyze_symbol_impact(
                graph_service=graph_service,
                code_retriever=MagicMock(),
                db=AsyncMock(),
                user=_make_user(1),
                workspace_id=10,
                repository_id=5,
                symbol="get_user",
            )
        )

    assert resp.status_code == 200
    graph_service.find_symbol_definitions.assert_called_once_with(
        symbol="get_user",
        file_query=None,
        project_ids=[2],
        limit=5,
    )
    graph_service.get_rich_usages.assert_called_once_with(
        "node-1", project_ids=[1, 2, 3]
    )
    graph_service.get_rich_callees.assert_called_once_with(
        "node-1", project_ids=[1, 2, 3]
    )


# ---------------------------------------------------------------------------
# 5. Access checks on other MCP endpoints & services
# ---------------------------------------------------------------------------


def test_other_mcp_endpoints_check_access_before_querying() -> None:
    graph_service = MagicMock(spec=GraphService)
    db = AsyncMock()
    user = _make_user(2)

    with patch(
        "app.api.mcp.graph.assert_project_access",
        new=AsyncMock(side_effect=AppException(ErrorCode.FORBIDDEN)),
    ):
        with pytest.raises(AppException) as exc1:
            asyncio.run(
                get_files(project_id=7, graph_service=graph_service, db=db, user=user)
            )
        assert exc1.value.error_code == ErrorCode.FORBIDDEN
        graph_service.list_files_in_projects.assert_not_called()

    with patch(
        "app.api.mcp.graph.assert_file_access",
        new=AsyncMock(side_effect=AppException(ErrorCode.FORBIDDEN)),
    ):
        with pytest.raises(AppException) as exc2:
            asyncio.run(
                get_file_structure(
                    file_id="f-1", graph_service=graph_service, db=db, user=user
                )
            )
        assert exc2.value.error_code == ErrorCode.FORBIDDEN
        graph_service.get_file_structure.assert_not_called()

    with patch(
        "app.api.mcp.graph.assert_node_access",
        new=AsyncMock(side_effect=AppException(ErrorCode.FORBIDDEN)),
    ):
        with pytest.raises(AppException) as exc3:
            asyncio.run(
                get_node_info(
                    node_id="n-1", graph_service=graph_service, db=db, user=user
                )
            )
        assert exc3.value.error_code == ErrorCode.FORBIDDEN
        graph_service.get_uast_node.assert_not_called()

    with patch(
        "app.api.mcp.api_map.assert_project_access",
        new=AsyncMock(side_effect=AppException(ErrorCode.FORBIDDEN)),
    ):
        with pytest.raises(AppException) as exc4:
            asyncio.run(
                get_project_endpoints(
                    project_id=7, graph_service=graph_service, db=db, user=user
                )
            )
        assert exc4.value.error_code == ErrorCode.FORBIDDEN
        with pytest.raises(AppException) as exc5:
            asyncio.run(
                get_project_calls(
                    project_id=7, graph_service=graph_service, db=db, user=user
                )
            )
        assert exc5.value.error_code == ErrorCode.FORBIDDEN
        graph_service.list_api_endpoints_in_project.assert_not_called()
        graph_service.list_api_calls_in_project.assert_not_called()


def test_general_and_vector_services_check_workspace_access() -> None:
    db = AsyncMock()
    user = _make_user(2)

    gen = GeneralService(session=db, current_agent=user)
    with patch(
        "app.services.general_service.assert_workspace_access",
        new=AsyncMock(side_effect=AppException(ErrorCode.FORBIDDEN)),
    ):
        with pytest.raises(AppException) as exc1:
            asyncio.run(gen.get_repositories(workspace_id=10))
        assert exc1.value.error_code == ErrorCode.FORBIDDEN

        with pytest.raises(AppException) as exc2:
            asyncio.run(gen.get_branches(workspace_id=10, repository_id=1))
        assert exc2.value.error_code == ErrorCode.FORBIDDEN

        with pytest.raises(AppException) as exc3:
            asyncio.run(
                gen.get_projects(workspace_id=10, repo_id=1, branch_name="main")
            )
        assert exc3.value.error_code == ErrorCode.FORBIDDEN

    retriever = MagicMock()
    vec = VectorService(retriever=retriever, db_session=db, current_agent=user)
    with patch(
        "app.services.vector_service.assert_workspace_access",
        new=AsyncMock(side_effect=AppException(ErrorCode.FORBIDDEN)),
    ):
        with pytest.raises(AppException) as exc4:
            asyncio.run(vec.search(workspace_id=10, query="auth"))
        assert exc4.value.error_code == ErrorCode.FORBIDDEN
        retriever.retrieve.assert_not_called()

    with patch(
        "app.services.vector_service.assert_repository_access",
        new=AsyncMock(side_effect=AppException(ErrorCode.FORBIDDEN)),
    ):
        with pytest.raises(AppException) as exc5:
            asyncio.run(
                vec.search_with_branch_filter(
                    repository_id=1, branch_name="main", query="auth"
                )
            )
        assert exc5.value.error_code == ErrorCode.FORBIDDEN
        retriever.retrieve.assert_not_called()
