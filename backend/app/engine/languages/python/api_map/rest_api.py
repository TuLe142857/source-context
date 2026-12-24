"""REST detection for Python: both approaches, merged later by ``build.merge_detections``."""

from typing import Any

from tree_sitter import Tree

from app.engine.api_map import text_pattern
from app.engine.api_map.context import ApiMapContext
from app.engine.api_map.handlers.api_handler import Detection
from app.engine.api_map.handlers.rest_api_handler import RestApiHandler
from app.engine.parser.uast import UASTNode

from .capture import collect_syntax
from .cst import site_object, text
from .frameworks import PYTHON_REST_FRAMEWORKS
from .rest_patterns import PYTHON_REST_PATTERNS


class PythonRestApiHandler(RestApiHandler):
    """Detect REST calls and endpoints in python files."""

    def collect_syntax(self, tree: Tree, root: UASTNode, path: str) -> None:
        """Record operands only for calls of interest to the registered frameworks."""
        method_names = frozenset().union(*(names for names, _, _ in PYTHON_REST_FRAMEWORKS.values()))
        collect_syntax(tree, root, path, method_names)

    def detect_api(self, ctx: ApiMapContext, paths: list[str]) -> list[Detection]:
        """Visit each file once and compose cross-file routes from scalar values."""
        states: dict[str, dict[str, Any]] = {name: {} for name in PYTHON_REST_FRAMEWORKS}
        patterns: list[Detection] = []
        for path in paths:
            patterns.extend(text_pattern.detect_file(self, ctx, path, PYTHON_REST_PATTERNS))
            self._visit_file(ctx, path, states)
        detections: list[Detection] = []
        for name, (_, _, finish) in PYTHON_REST_FRAMEWORKS.items():
            detections.extend(finish(states[name], self, ctx))
        return detections + patterns

    def _visit_file(self, ctx: ApiMapContext, path: str, states: dict[str, dict[str, Any]]) -> None:
        for site in ctx.syntax(path).sites():
            obj = site_object(ctx, path, site)
            method = text(site["method"])
            for name, (names, visit, _) in PYTHON_REST_FRAMEWORKS.items():
                if method in names:
                    visit(states[name], ctx, path, site, obj)
