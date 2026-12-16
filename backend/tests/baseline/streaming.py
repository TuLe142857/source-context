"""Storage and lifetime assertions run inside the isolated replay process."""

from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from app.embedding.code_enricher import StaticCodeEnricher
from app.embedding.code_enricher.llm_code_enricher import LLMCodeEnricher
from app.embedding.embedding_pipeline import embed_candidates
from app.embedding.graph_nodes import graph_candidates
from app.embedding.utils import EnrichedNodeData
from app.engine.api_map import ApiMapContext, detect_apis
from app.engine.graph.files import StoredFile
from app.engine.registry import ParserSpec
from app.indexing import stages


async def check_capture(root: Path) -> None:
    """Check scan boundaries and resolve framework calls off the checkout, without SCIP."""
    folder = root / "local"
    folder.mkdir()
    for ignored in ("venv", ".git", "node_modules", "__pycache__"):
        (folder / ignored).mkdir()
        (folder / ignored / "hidden.py").touch()
    (folder / "empty.py").touch()
    (folder / "inside_checkout.py").symlink_to(root / "server/main.py")
    (folder / "outside_checkout.py").symlink_to(Path(__file__).resolve())
    (folder / "big.py").write_bytes(b"#" * (stages.settings.git.scanner_max_file_size_bytes + 1))
    (folder / "notes.md").touch()
    (folder / "bad.py").write_text("def ok(): pass\nif (")
    (folder / "routes.py").write_text("""from fastapi import FastAPI, APIRouter as R
app = FastAPI()
router = R(prefix="/users")
def list_users():
    return []
router.add_api_route("/all", list_users, methods=["GET", "POST"])
app.include_router(router, prefix="/v1")
app.include_router(router, prefix="/v2")
""")
    (folder / "users.ts").write_text("""import { Controller, Get } from "@nestjs/common";
const prefix = "orders";
@Controller(prefix)
export class Orders {
  @Get(":id")
  findOne() { return "Tú"; }
}
""")
    with pytest.raises(ValueError, match="Invalid root"):
        await stages.parse_tree_sitter_ast_stage(-3, "..", root)

    files = await stages.parse_tree_sitter_ast_stage(-3, "local", root)
    assert set(files) == {"routes.py", "users.ts", "empty.py", "bad.py", "inside_checkout.py"}
    assert files["empty.py"].read_nodes().nodes == []
    assert "ok" in [node.name for node in files["bad.py"].read_nodes().nodes]
    folder.rename(root / "moved")
    with patch.object(ParserSpec, "parser", side_effect=AssertionError("Unexpected reparse")):
        ctx = ApiMapContext(3, files)
        detections = detect_apis(ctx)
        assert detections is not None
        endpoints = {
            node.signature
            for node, anchor in detections
            if anchor and (node.metadata or {}).get("detector") == "framework"
        }
        assert {
            "GET /orders/:id",
            "GET /v1/users/all",
            "POST /v1/users/all",
            "GET /v2/users/all",
            "POST /v2/users/all",
        } <= endpoints, endpoints
        assert len(ctx._views) <= 2
        candidates = list(graph_candidates(files.values(), 1, 1))
        method = next(item for item in candidates if item.name == "findOne")
        assert method.scope_name == "Orders" and '"Tú"' in method.source_code
        StaticCodeEnricher().enrich_node(method)
        assert method.summary == f"Orders.{method.signature}"
        client = Mock()
        client.chat.return_value = "Fixture summary."
        LLMCodeEnricher(client).enrich_node(method)
        assert method.source_code in client.chat.call_args.kwargs["message"]
        assert method.formatted_embed_text == f"{method.signature}\n\nFixture summary."


def check_embedding() -> None:
    """Check both limits, summary writes and release of vectors between batches."""

    def make(index: int) -> EnrichedNodeData:
        return EnrichedNodeData(1, 2, str(index), "function", "function", "f", "a.py", "def f()", "Tú", None)

    embedder = Mock(dimensions=2)
    embedder.embed_documents.side_effect = lambda texts: [[1.0, 0.0] for _ in texts]
    store = Mock()
    batches: list[list[str]] = []

    build = Mock(uid=-3, indexing_job_id=101)

    def upsert(batch: list[EnrichedNodeData], vector_size: int, root: Mock) -> int:
        assert root is build
        assert all(len(node.embedding or []) == vector_size for node in batch)
        assert all(node.embedding is None for node in candidates if node not in batch)
        batches.append([node.node_id for node in batch])
        return len(batch)

    store.upsert_batch.side_effect = upsert
    with patch("app.embedding.embedding_pipeline.db") as graph:
        graph.cypher_query.side_effect = lambda query, params: ([[len(params["batch"])]], [])
        for limit, size, expected in [(2, 10000, [2, 2, 1]), (50, 190, [2, 2, 1]), (50, 1, [1] * 5)]:
            batches.clear()
            graph.reset_mock()
            candidates = [make(i) for i in range(5)]
            assert embed_candidates(candidates, embedder, StaticCodeEnricher(), store, None, build, limit, size) == 5
            assert [len(batch) for batch in batches] == expected, batches
            assert [
                [item["uid"] for item in call.args[1]["batch"]] for call in graph.cypher_query.call_args_list
            ] == batches
            assert all(item.embedding is None and not item.source_code for item in candidates)

        store.upsert_batch.side_effect = None
        store.upsert_batch.return_value = 0
        graph.reset_mock()
        with pytest.raises(RuntimeError, match="Qdrant"):
            embed_candidates([make(1)], embedder, StaticCodeEnricher(), store, None, build)
        graph.cypher_query.assert_called_once()
        store.upsert_batch.reset_mock()
        graph.cypher_query.side_effect = None
        graph.cypher_query.return_value = ([[0]], [])
        with pytest.raises(RuntimeError, match="Invalid embedding ownership"):
            embed_candidates([make(1)], embedder, StaticCodeEnricher(), store, None, build)
        store.upsert_batch.assert_not_called()


def check_storage() -> None:
    """Reject a mismatched object, close its stream, and skip S3 for empty files."""
    with patch("app.engine.graph.files.get_s3_client") as client:
        assert StoredFile("empty.py", "uid", None, -3).source() == b""
        client.assert_not_called()
        body = BytesIO(b"wrong version")
        client.return_value.get_object.return_value = {"Body": body}
        with pytest.raises(ValueError, match="checksum"):
            StoredFile("app.py", "uid", "source_code_file/sha256/bad", -3).source()
        assert body.closed


def check_detection_identity() -> None:
    """Merge repeated detections while keeping distinct locations and full route paths."""
    from app.engine.api_map.build import merge_detections
    from app.engine.api_map.handlers.api_handler import Detection
    from app.engine.graph.model import RestCallNodeModel, RestEndpointNodeModel

    location = ("routes.py", 10, 20)
    other_call = ("routes.py", 24, 34)

    def endpoint(path: str, detector: str, confidence: float) -> Detection:
        return (
            RestEndpointNodeModel(
                signature=f"GET {path}",
                http_method="GET",
                path=path,
                match_key="/users/{}",
                metadata={"detector": detector, "confidence": confidence},
            ),
            location,
        )

    def call(anchor: tuple[str, int, int]) -> Detection:
        return (RestCallNodeModel(signature="GET /users/42", http_method="GET", path="/users/42"), anchor)

    best = endpoint("/users/{id}", "framework", 0.9)
    other_path = endpoint("/users/{name}", "framework", 0.8)
    pattern = endpoint("/users/{id}", "pattern", 1)
    weaker = endpoint("/users/{id}", "framework", 0.7)
    first, second = call(location), call(other_call)
    merged = merge_detections([pattern, weaker, best, other_path, first, second])
    assert all(
        actual[0] is expected[0] and actual[1] == expected[1]
        for actual, expected in zip(merged, [best, other_path, first, second], strict=True)
    )
