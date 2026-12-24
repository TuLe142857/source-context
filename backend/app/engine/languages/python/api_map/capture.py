"""Capture API operands and lexical bindings before discarding the parser tree."""

from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache, partial
from pathlib import Path

from tree_sitter import Language, Node, Query, QueryCursor, Tree

from app.engine.api_map.syntax import LocalBindings, RawBinding, ScopeBindings, collect_facts
from app.engine.parser.uast import UASTNode

_SCOPES = ("function_definition", "class_definition", "lambda")


_FIELDS = {
    "call": ("function", "arguments"),
    "attribute": ("object", "attribute"),
    "keyword_argument": ("name", "value"),
    "binary_operator": ("left", "right", "operator"),
    "interpolation": ("expression",),
    "subscript": ("value", "subscript"),
}
_SEQUENCES = frozenset(
    {
        "argument_list",
        "type",
        "string",
        "concatenated_string",
        "parenthesized_expression",
        "await",
        "conditional_expression",
        "list",
        "tuple",
        "set",
    }
)


def collect_syntax(tree: Tree, root: UASTNode, path: str, method_names: frozenset[str]) -> None:
    """Attach spans and binding facts needed by the framework detectors."""
    collect_facts(
        tree,
        root,
        path,
        iter_sites(tree, method_names),
        scope_name,
        _binding_at,
        partial(_local_binding, LocalBindings(_scope_bindings)),
        _FIELDS,
        _SEQUENCES,
    )


@lru_cache
def _sites_query(grammar: Language) -> Query:
    return Query(
        grammar,
        (Path(__file__).parent / "sites.scm").read_text(encoding="utf-8"),
    )


def text(node: Node | None) -> str:
    """Read a name while parsing the file."""
    if node is None or node.text is None:
        return ""
    return node.text.decode("utf-8", errors="replace")


def iter_sites(tree: Tree, method_names: frozenset[str]) -> Iterator[dict[str, Node]]:
    """Decorator and call sites of a file whose called name is in ``method_names``.

    A decorator's ``call`` also matches the plain-call pattern, and that match completes before
    the decorator one, so decorator matches (pattern 0) are sorted first and their call is not
    yielded twice.
    """

    matches = QueryCursor(_sites_query(tree.language)).matches(tree.root_node)
    matches.sort(key=lambda match: (match[0] != 0, match[1]["site"][0].start_byte))
    seen: set[tuple[int, int]] = set()
    for _, captures in matches:
        site = {name: nodes[0] for name, nodes in captures.items()}
        span = (site["site"].start_byte, site["site"].end_byte)
        if span in seen or text(site["method"]) not in method_names:
            continue
        seen.add(span)
        yield site


def scope_name(node: Node) -> str:
    """``UserClient.fetch`` for a node inside that method (a definition includes its own name)."""

    names: list[str] = []
    current: Node | None = node
    while current is not None:
        if current.type in ("function_definition", "class_definition"):
            names.append(text(current.child_by_field_name("name")))
        current = current.parent
    return ".".join(reversed(names)) or "<module>"


# ---------------------------------------------------------------------- bindings


def _binding_at(path: str, node: Node) -> RawBinding | None:
    """Climb from a definition identifier to the construct that binds it."""

    while node is not None and node.parent is not None:
        parent = node.parent
        if parent.type in ("attribute", "as_pattern_target"):
            node = parent  # self.x = ... / with ... as x
            continue
        if parent.type == "assignment":
            left = parent.child_by_field_name("left")
            if left is None or left.id != node.id:
                return None
            return _assignment_binding(path, parent)
        if parent.type == "as_pattern" and node.type == "as_pattern_target":
            return "value", path, parent.named_children[0]
        if parent.type in ("typed_parameter", "typed_default_parameter"):
            annotation = parent.child_by_field_name("type")
            return ("annotation", path, annotation) if annotation is not None else None
        if parent.type in ("function_definition", "class_definition"):
            return "definition", path, parent
        return None
    return None


def _assignment_binding(path: str, assignment: Node) -> RawBinding | None:
    right = assignment.child_by_field_name("right")
    if right is not None:
        return "value", path, right
    annotation = assignment.child_by_field_name("type")
    return ("annotation", path, annotation) if annotation is not None else None


def _local_binding(bindings: LocalBindings, path: str, node: Node) -> RawBinding | None:
    """Same-file fallback: the enclosing scopes of a name, or the class of ``self.x``."""

    if node.type == "identifier":
        name = text(node)
        scope: Node | None = node.parent
        while scope is not None:
            if scope.type in ("function_definition", "lambda"):
                if _is_parameter(scope, name):
                    return _parameter_binding(path, scope, name)
                found = bindings.lookup(path, scope, name, node.start_byte)
                if found is not None:
                    return found
            elif scope.type == "module":
                return bindings.lookup(path, scope, name, node.start_byte)
            scope = scope.parent
        return None

    if node.type == "attribute":
        owner = node.child_by_field_name("object")
        if owner is None or text(owner) not in ("self", "cls"):
            return None
        attribute = text(node.child_by_field_name("attribute"))
        cls: Node | None = node.parent
        while cls is not None and cls.type != "class_definition":
            cls = cls.parent
        return _class_attribute(path, cls, attribute) if cls is not None else None
    return None


def _is_parameter(function: Node, name: str) -> bool:
    parameters = function.child_by_field_name("parameters")
    return parameters is not None and any(text(_parameter_name(child)) == name for child in parameters.named_children)


def _parameter_name(parameter: Node) -> Node | None:
    if parameter.type == "identifier":
        return parameter
    named = parameter.child_by_field_name("name")
    return named if named is not None else (parameter.named_children[0] if parameter.named_children else None)


def _parameter_binding(path: str, function: Node, name: str) -> RawBinding | None:
    parameters = function.child_by_field_name("parameters")
    for child in parameters.named_children if parameters is not None else []:
        if text(_parameter_name(child)) == name and child.type in (
            "typed_parameter",
            "typed_default_parameter",
        ):
            annotation = child.child_by_field_name("type")
            return ("annotation", path, annotation) if annotation is not None else None
    return None


def _scope_nodes(scope: Node) -> Iterator[Node]:
    """Descendants of a scope, without entering nested functions and classes."""

    stack = list(reversed(scope.children))
    while stack:
        node = stack.pop()
        yield node
        if node.type not in _SCOPES:
            stack.extend(reversed(node.children))


def _scope_bindings(path: str, scope: Node) -> ScopeBindings:
    result: ScopeBindings = {}
    for node in _scope_nodes(scope):
        if node.type == "assignment":
            left = node.child_by_field_name("left")
            if left is None or left.type != "identifier":
                continue
            name = text(left)
            bound = _assignment_binding(path, node)
        elif node.type == "as_pattern" and node.named_children:
            name = text(node.child_by_field_name("alias"))
            bound = ("value", path, node.named_children[0])
        elif node.type in ("function_definition", "class_definition"):
            name = text(node.child_by_field_name("name"))
            bound = ("definition", path, node)
        else:
            continue
        if name and bound is not None:
            result.setdefault(name, []).append((node.start_byte, bound))
    return result


def _class_attribute(path: str, cls: Node, attribute: str) -> RawBinding | None:
    """``x = ...`` in the class body, else the first ``self.x = ...`` in one of its methods."""

    body = cls.child_by_field_name("body")
    if body is None:
        return None
    for statement in body.named_children:
        if statement.type == "expression_statement" and statement.named_children:
            assignment = statement.named_children[0]
            left = assignment.child_by_field_name("left") if assignment.type == "assignment" else None
            if left is not None and left.type == "identifier" and text(left) == attribute:
                return _assignment_binding(path, assignment)
    stack = list(body.children)
    while stack:
        node = stack.pop(0)
        if node.type == "assignment":
            left = node.child_by_field_name("left")
            if (
                left is not None
                and left.type == "attribute"
                and text(left.child_by_field_name("object")) == "self"
                and text(left.child_by_field_name("attribute")) == attribute
            ):
                return _assignment_binding(path, node)
        if node.type != "class_definition":
            stack.extend(node.children)
    return None
