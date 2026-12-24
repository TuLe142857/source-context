"""Capture API operands and lexical bindings before discarding the parser tree."""

from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache, partial
from pathlib import Path

from tree_sitter import Language, Node, Query, QueryCursor, QueryError, Tree

from app.engine.api_map.syntax import LocalBindings, RawBinding, ScopeBindings, collect_facts
from app.engine.parser.uast import UASTNode

FUNCTION_VALUES = frozenset({"arrow_function", "function_expression", "function", "generator_function"})
DECLARATIONS = frozenset(
    {
        "function_declaration",
        "generator_function_declaration",
        "class_declaration",
        "abstract_class_declaration",
        "method_definition",
    }
)
_SCOPES = FUNCTION_VALUES | DECLARATIONS | {"class_body"}
WRAPPERS = frozenset(
    {
        "parenthesized_expression",
        "await_expression",
        "as_expression",
        "satisfies_expression",
        "non_null_expression",
        "type_assertion",
    }
)
NAME_NODES = frozenset({"identifier", "shorthand_property_identifier"})

_FIELDS = {
    "call_expression": ("function", "arguments"),
    "new_expression": ("constructor", "arguments"),
    "member_expression": ("object", "property"),
    "pair": ("key", "value"),
    "binary_expression": ("left", "right", "operator"),
    "ternary_expression": ("consequence", "alternative"),
    "generic_type": ("name",),
    **{kind: ("name",) for kind in FUNCTION_VALUES},
}
_SEQUENCES = WRAPPERS | frozenset(
    {"arguments", "object", "type_annotation", "string", "template_string", "template_substitution"}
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
    source = (Path(__file__).parent / "sites.scm").read_text(encoding="utf-8")
    try:
        return Query(grammar, source)
    except QueryError:  # a grammar without decorators in class bodies: drop that pattern
        return Query(grammar, "; <receiver>" + source.split("; <receiver>", 1)[1])


def text(node: Node | None) -> str:
    """Read a name while parsing the file."""
    if node is None or node.text is None:
        return ""
    return node.text.decode("utf-8", errors="replace")


def iter_sites(tree: Tree, method_names: frozenset[str]) -> Iterator[dict[str, Node]]:
    """Decorator and call sites whose called name is in ``method_names``.

    The call inside a decorator also matches the bare-call pattern; decorator matches are
    sorted first and the call is not yielded twice. A decorator site gets ``handler``: the class
    member it decorates.
    """

    matches = QueryCursor(_sites_query(tree.language)).matches(tree.root_node)
    matches.sort(key=lambda match: ("decorator" not in match[1], match[1]["site"][0].start_byte))
    seen: set[tuple[int, int]] = set()
    for _, captures in matches:
        site = {name: nodes[0] for name, nodes in captures.items()}
        span = (site["site"].start_byte, site["site"].end_byte)
        if span in seen or text(site["method"]) not in method_names:
            continue
        seen.add(span)
        if "decorator" in site:
            member = _decorated_member(site["decorator"])
            if member is None:
                continue
            site["handler"] = member
            del site["decorator"]
            for i, call in enumerate(_class_decorators(member)):
                site[f"controller{i}"] = call
        yield site


def _decorated_member(decorator: Node) -> Node | None:
    sibling = decorator.next_named_sibling
    while sibling is not None and sibling.type in ("decorator", "comment"):
        sibling = sibling.next_named_sibling
    return sibling if sibling is not None and sibling.type == "method_definition" else None


def scope_name(node: Node) -> str:
    """``ProductsClient.list`` / ``getUser`` / ``<module>`` for a node (definitions include their name)."""

    names: list[str] = []
    current: Node | None = node
    while current is not None:
        if current.type in DECLARATIONS:
            names.append(text(current.child_by_field_name("name")))
        elif current.type == "variable_declarator":
            value = current.child_by_field_name("value")
            if value is not None and value.type in FUNCTION_VALUES:
                names.append(text(current.child_by_field_name("name")))
        current = current.parent
    return ".".join(name for name in reversed(names) if name) or "<module>"


# ---------------------------------------------------------------------- bindings


def _binding_at(path: str, node: Node) -> RawBinding | None:
    """Climb from a definition identifier to the construct that binds it."""

    while node is not None and node.parent is not None:
        parent = node.parent
        if parent.type == "member_expression" and _same(parent.child_by_field_name("property"), node):
            node = parent  # this.client = ...
            continue
        if parent.type == "variable_declarator" and _same(parent.child_by_field_name("name"), node):
            return _declarator_binding(path, parent)
        if parent.type in DECLARATIONS and _same(parent.child_by_field_name("name"), node):
            return "definition", path, parent
        if parent.type == "assignment_expression" and _same(parent.child_by_field_name("left"), node):
            right = parent.child_by_field_name("right")
            return ("value", path, right) if right is not None else None
        if parent.type in ("public_field_definition", "field_definition"):
            return _field_binding(path, parent)
        if parent.type in ("required_parameter", "optional_parameter"):
            annotation = parent.child_by_field_name("type")
            return ("annotation", path, annotation) if annotation is not None else None
        return None
    return None


def _same(a: Node | None, b: Node) -> bool:
    return a is not None and a.start_byte == b.start_byte and a.end_byte == b.end_byte


def _declarator_binding(path: str, declarator: Node) -> RawBinding | None:
    value = declarator.child_by_field_name("value")
    if value is None:
        annotation = declarator.child_by_field_name("type")
        return ("annotation", path, annotation) if annotation is not None else None
    if value.type in FUNCTION_VALUES:
        return "definition", path, declarator
    return "value", path, value


def _field_binding(path: str, field: Node) -> RawBinding | None:
    value = field.child_by_field_name("value")
    if value is not None:
        return ("definition", path, field) if value.type in FUNCTION_VALUES else ("value", path, value)
    annotation = field.child_by_field_name("type")
    return ("annotation", path, annotation) if annotation is not None else None


def _local_binding(bindings: LocalBindings, path: str, node: Node) -> RawBinding | None:
    """Same-file fallback: enclosing scopes of a name, or the class of ``this.x``."""

    if node.type in NAME_NODES:
        name = text(node)
        scope: Node | None = node.parent
        while scope is not None:
            if scope.type in FUNCTION_VALUES or scope.type in (
                "function_declaration",
                "method_definition",
            ):
                parameter = _parameter(scope, name)
                if parameter is not None:
                    annotation = parameter.child_by_field_name("type")
                    return ("annotation", path, annotation) if annotation is not None else None
                found = bindings.lookup(path, scope, name, node.start_byte)
                if found is not None:
                    return found
            elif scope.type == "program":
                return bindings.lookup(path, scope, name, node.start_byte)
            scope = scope.parent
        return None

    if node.type == "member_expression" and text(node.child_by_field_name("object")) == "this":
        member = text(node.child_by_field_name("property"))
        body: Node | None = node.parent
        while body is not None and body.type != "class_body":
            body = body.parent
        return _class_member(path, body, member) if body is not None else None
    return None


def _parameter(function: Node, name: str) -> Node | None:
    parameters = function.child_by_field_name("parameters") or function.child_by_field_name("parameter")
    if parameters is None:
        return None
    if parameters.type == "identifier":
        return parameters if text(parameters) == name else None
    for child in parameters.named_children:
        pattern = child.child_by_field_name("pattern") or child.child_by_field_name("left") or child
        if text(pattern) == name:
            return child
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
        if node.type == "variable_declarator":
            name = text(node.child_by_field_name("name"))
            bound = _declarator_binding(path, node)
        elif node.type in DECLARATIONS:
            name = text(node.child_by_field_name("name"))
            bound = ("definition", path, node)
        else:
            continue
        if name and bound is not None:
            result.setdefault(name, []).append((node.start_byte, bound))
    return result


def _class_member(path: str, body: Node, member: str) -> RawBinding | None:
    """A field ``x = ...``, a constructor ``this.x = ...`` or a parameter property ``private x: T``."""

    for child in body.named_children:
        if child.type in ("public_field_definition", "field_definition"):
            if text(child.child_by_field_name("name") or child.child_by_field_name("property")) == member:
                return _field_binding(path, child)
    for node in _scope_nodes_deep(body):
        if node.type == "assignment_expression":
            left = node.child_by_field_name("left")
            if (
                left is not None
                and left.type == "member_expression"
                and text(left.child_by_field_name("object")) == "this"
                and text(left.child_by_field_name("property")) == member
            ):
                right = node.child_by_field_name("right")
                return ("value", path, right) if right is not None else None
        elif node.type == "required_parameter" and any(c.type == "accessibility_modifier" for c in node.children):
            if text(node.child_by_field_name("pattern")) == member:
                annotation = node.child_by_field_name("type")
                return ("annotation", path, annotation) if annotation is not None else None
    return None


def _scope_nodes_deep(body: Node) -> Iterator[Node]:
    stack = list(body.children)
    while stack:
        node = stack.pop(0)
        yield node
        if node.type not in ("class_declaration", "class"):
            stack.extend(node.children)


def _class_decorators(member: Node) -> Iterator[Node]:
    cls: Node | None = member.parent
    while cls is not None and cls.type not in (
        "class_declaration",
        "abstract_class_declaration",
        "class",
    ):
        cls = cls.parent
    if cls is None:
        return
    decorators = [c for c in cls.children if c.type == "decorator"]
    if cls.parent is not None and cls.parent.type == "export_statement":
        decorators += [c for c in cls.parent.children if c.type == "decorator"]
    for decorator in decorators:
        call = decorator.named_children[0] if decorator.named_children else None
        if call is None or call.type != "call_expression":
            continue
        yield call
