"""Check build isolation and MCP visibility in the disposable baseline stores."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import pytest
from neomodel import db
from qdrant_client.models import FieldCondition, Filter, MatchValue, PointStruct

from app.api.mcp import graph as routes
from app.core import AppException
from app.engine.graph import files as graph_files
from app.engine.graph.files import iter_build_files
from app.engine.graph.model import ProjectNodeModel
from app.engine.graph.service import GraphService
from app.indexing.stages import new_root_uid, require_published
from app.infra.qdrant import QdrantVectorStore
from app.retrieval.retriever import CodeRetriever
from app.services import access_control
from app.services.vector_service import VectorService


def _points(uid: int) -> Filter:
    return Filter(must=[FieldCondition(key="project_id", match=MatchValue(value=uid))])


def simulate_activation(
    store: QdrantVectorStore, roots: dict[int, ProjectNodeModel], job: SimpleNamespace, case: str
) -> None:
    """Seed the next ACTIVE fixture only after checking isolation, without production publish."""
    with pytest.raises(RuntimeError, match="has not been published"):
        require_published(roots)
    graph = GraphService(Mock())
    assert len({root.uid for root in roots.values()}) == 2
    if case != "clean":
        assert [row["signature"] for row in graph.list_api_endpoints_in_project(1)] == [
            "GET /api/old",
            "GET /api/users",
        ]
        assert len(graph.list_files_in_projects(1)) == 2
    for project_id, root in roots.items():
        assert root.uid < 0 and root.status == "BUILDING" and root.started_at
        assert root.indexing_job_id == job.id and root.commit_hash == job.commit_sha
        assert not graph.list_files_in_projects(root.uid)
        if case == "force":
            files = list(iter_build_files(root.uid, page_size=1))
            assert len(files) == (2 if project_id == 1 else 3)
            assert all(file.root_uid == root.uid for file in files)
            assert set(graph.list_files_in_projects(project_id)).isdisjoint((f.path, f.uid) for f in files)
        assert db.cypher_query(
            """
            MATCH (:Project {uid: $root})-[:EXPOSES_API|HAS_API_CALL]->(a:Api)
            RETURN DISTINCT a.project_id
        """,
            {"root": root.uid},
        )[0] == [[project_id]]
        points, _ = store.client.scroll(store.collection_name, scroll_filter=_points(root.uid))
        assert points and all(point.payload and point.payload["indexing_job_id"] == job.id for point in points)
        assert not graph.get_nodes_source_metadata([p.payload["node_id"] for p in points if p.payload])
        if case != "clean":
            retired = -job.id * 10 - project_id
            store.client.set_payload(store.collection_name, {"project_id": retired}, points=_points(project_id))
            db.cypher_query(
                """
                MATCH (p:Project {uid: $id}) SET p.uid = $retired, p.status = 'RETIRED'
                """,
                {"id": project_id, "retired": retired},
            )
        store.client.set_payload(store.collection_name, {"project_id": project_id}, points=_points(root.uid))
        db.cypher_query(
            """
            MATCH (p:Project {uid: $uid}) SET p.uid = $id, p.status = 'ACTIVE'
            """,
            {"uid": root.uid, "id": project_id},
        )
    require_published(roots)


async def verify_scope(store: QdrantVectorStore) -> None:
    """Check read isolation across both stores."""
    db.cypher_query("""
        CREATE (:Project {uid: 8}), (:Project {uid: 9, status: 'FAILED'}),
               (:Project {uid: -8, status: 'ACTIVE'}), (:Project {uid: -9, status: 'PUBLISHING'})
    """)
    assert GraphService.active_project_ids([1, -8, -9, 8, 9]) == [1]
    s3 = Mock()
    graph = GraphService(s3)
    rows, _ = db.cypher_query("""
        MATCH (p:Project)-[:INCLUDES]->(f:File), (n:Node {file_node_uid: f.uid, name: 'users'})
        WHERE p.uid < 0 AND n:Function
        RETURN p.uid, f.uid, n.uid
    """)
    assert len(rows) == 3
    for root_uid, file_id, node_id in rows:
        assert graph.get_file_project_id(file_id) is None
        assert graph.get_node_project_id(node_id) is None
        assert graph.get_node_api_endpoints(node_id) == []
        assert not graph.find_files_by_path(file_id, [1, root_uid])
        assert not graph.list_api_endpoints_in_project(root_uid)
        with pytest.raises(AppException):
            graph.get_file_content(file_id)
        with pytest.raises(AppException):
            graph.get_node_content(node_id)
        with pytest.raises(AppException):
            await access_control.assert_node_access(Mock(), Mock(), graph, node_id, [1, root_uid])
    for uid in [8, 9, -8, -9]:
        assert not graph.list_api_calls_in_project(uid)
        assert not graph.get_unused_nodes_in_project(uid)
    assert not graph.find_symbol_definitions("old", [1, 2])
    ((users, file),) = graph.find_symbol_definitions("users", [1])
    ((greeting, _),) = graph.find_symbol_definitions("greeting", [1])
    for allowed in ([], [2]):
        assert graph.get_direct_callers(users, file, allowed) == ("", [])
        assert graph.get_direct_callees(users, file, allowed) == ("", [])
        with pytest.raises(AppException):
            await access_control.assert_file_access(Mock(), Mock(), graph, file.uid, allowed)
        with pytest.raises(AppException):
            await access_control.assert_node_access(Mock(), Mock(), graph, users.uid, allowed)

    # Erroneous edges to both an unauthorized ACTIVE project and retired code.
    db.cypher_query(
        """
        MATCH (u:Node {uid: $uid}), (other:Function)
        WHERE other.uid IN $foreign OR other.name = 'View'
        CREATE (u)-[:REFERENCE_TO]->(other), (other)-[:REFERENCE_TO]->(u)
    """,
        {"uid": users.uid, "foreign": [row[2] for row in rows]},
    )
    assert not graph.find_usage(users.uid)
    assert [item["id"] for item in graph.find_callees(users.uid)] == [greeting.uid]
    assert graph.get_direct_callers(users, file, [1], include_target_code=False) == ("", [])
    hierarchy = graph.get_call_hierarchy(users, [1])
    assert not hierarchy["incoming"]["tree"]
    assert [item["node_id"] for item in hierarchy["outgoing"]["tree"]] == [greeting.uid]
    assert graph.get_unused_nodes_in_project(1) == graph.get_unused_nodes_in_file(file.uid)
    assert not s3.get_object.called
    await _verify_vectors(store, graph, users.uid, rows[0][2])


async def _verify_vectors(store: QdrantVectorStore, graph: GraphService, users_uid: str, hidden_uid: str) -> None:
    client = store.client
    name = store.collection_name
    embedder = Mock()
    embedder.embed_query.return_value = [0.0, 1.0]
    retriever = CodeRetriever(embedder, client, name)
    session = AsyncMock()
    session.scalars.return_value = Mock()
    session.scalars.return_value.all.return_value = [8, 9]
    vector = VectorService(retriever, graph, session, Mock())
    with patch.object(access_control, "assert_workspace_access", new_callable=AsyncMock):
        assert not await vector.search(1, "empty")
    assert not retriever.retrieve("empty", [-8, 0])
    embedder.embed_query.assert_not_called()

    def point(node_id: str, project_id: int | None) -> PointStruct:
        payload = {"node_id": node_id, "workspace_id": 1, "repo_id": 1, "indexing_job_id": 101}
        if project_id is not None:
            payload["project_id"] = project_id
        return PointStruct(id=str(uuid4()), vector=[0.0, 1.0], payload=payload)

    # These score above every valid candidate. Filtering only after top-k fails here.
    client.upsert(name, points=[point(hidden_uid, -7), point(hidden_uid, None), point(hidden_uid, 2)])
    hits = retriever.retrieve("users", [1], top_k=1, include_tests=True)
    assert len(hits) == 1 and hits[0].project_id == 1
    assert graph.get_node_project_id(hits[0].node_id) == 1
    with patch("app.indexing.stages.secrets.randbelow", side_effect=[4, 7, 6, 5]):
        assert new_root_uid(store, {-5}) == -6

    # Point moved ahead of its graph, plus an active node tagged as the wrong project.
    client.upsert(name, points=[point(hidden_uid, 1), point(users_uid, 2)])
    invalid = retriever.retrieve("mismatch", [1, 2], top_k=3, include_tests=True)
    assert len(invalid) == 3
    assert not vector._hydrate_and_dedup(invalid, 3, True, True)
    assert isinstance(graph.s3_client, Mock)
    graph.s3_client.get_object.assert_not_called()
    session.scalars.return_value.all.return_value = [1, 8, 9]
    graph.s3_client = graph_files.get_s3_client()
    with patch.object(access_control, "assert_workspace_access", new_callable=AsyncMock):
        results = await vector.search(1, "users")
    with patch.object(access_control, "assert_repository_access", new_callable=AsyncMock):
        assert await vector.search_repository(1, "users")
    assert results and all(graph.get_node_project_id(r.node_id) == 1 and r.raw_code for r in results)
    with patch.object(retriever, "retrieve", wraps=retriever.retrieve) as search:
        node, _ = await routes._resolve_target_symbol(session, Mock(), "unknown", None, None, [1], 1, graph, retriever)
        assert graph.get_node_project_id(node.uid) == 1
        assert search.call_args.kwargs["project_ids"] == [1]
        with patch.object(access_control, "assert_workspace_access", new_callable=AsyncMock):
            response = await routes.resolve_file_structure(
                graph, retriever, session, Mock(), file="unknown", workspace_id=1
            )
        assert search.call_args.kwargs["project_ids"] == [1]
        assert search.call_count == 2
        data = json.loads(bytes(response.body))["data"]
        assert data and all(graph.get_file_project_id(row["file_id"]) == 1 for row in data)
