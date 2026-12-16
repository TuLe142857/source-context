"""Protocol handler interface shared by every API kind and language."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Any, Literal

from app.engine.graph.model import ApiNodeModel

if TYPE_CHECKING:
    from tree_sitter import Tree

    from app.engine.api_map.context import ApiMapContext
    from app.engine.parser.uast import UASTNode

API_KIND = Literal["rest", "sse", "websocket", "grpc", "graphql"]

type Anchor = tuple[str, int, int]
"""``(file path, start_byte, end_byte)`` of the UAST node an API hangs on: the handler
``Function`` of an endpoint, the ``Call`` of a call. Spans equal the tree-sitter node spans."""

type Detection = tuple[ApiNodeModel, Anchor | None]
"""An unsaved API node and where it sits in the code."""


def is_test_path(path: str) -> bool:
    """Whether a file belongs to the test suite: calls there hit the app under test, not a service."""

    file = PurePosixPath(path)
    return (
        bool({"test", "tests"} & set(file.parts[:-1])) or file.name.startswith("test_") or file.stem.endswith("_test")
    )


def api_metadata(node: ApiNodeModel) -> dict[str, Any]:
    """``metadata`` of an API node: ``detector``, ``rule``, ``confidence``... (never ``None``)."""

    return node.metadata or {}


def detection_confidence(node: ApiNodeModel) -> float:
    """Confidence the detector gave this node, kept in ``metadata``."""

    value = api_metadata(node).get("confidence", 0.5)
    return float(value) if isinstance(value, int | float) else 0.5


class ApiHandler(ABC):
    """Interface for detecting API endpoints and calls within a protocol."""

    kind: API_KIND

    @abstractmethod
    def collect_syntax(self, tree: Tree, root: UASTNode, path: str) -> None:
        """Attach optional detector facts while parsing a single file."""

    @abstractmethod
    def detect_api(self, ctx: ApiMapContext, paths: list[str]) -> list[Detection]:
        """Return endpoints and calls from the files assigned to this detector."""
