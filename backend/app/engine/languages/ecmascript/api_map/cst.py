"""Resolve stored expressions through local bindings and project SCIP symbols."""

from __future__ import annotations

import re

from app.engine.api_map.context import ApiMapContext
from app.engine.api_map.handlers.rest_api_handler import join_url
from app.engine.api_map.syntax import Binding, Expression
from app.engine.api_map.syntax import Site as Site
from app.engine.scip.reader.symbol import is_local_symbol

from .capture import FUNCTION_VALUES as FUNCTION_VALUES
from .capture import NAME_NODES, WRAPPERS

type Bound = tuple[str, Expression]

type ObjectInfo = tuple[str | None, Bound | None, str | None]
"""``(kind, constructor, key)``, see :func:`resolve_object`."""

MAX_DEPTH = 8

_ENV = re.compile(r"^(?:process\.env|import\.meta\.env)\.([A-Za-z_]\w*)$")


def text(node: Expression | None) -> str:
    """Decode an operand directly from its source span."""
    return node.text.decode("utf-8", errors="replace") if node is not None else ""


def unwrap(node: Expression | None) -> Expression | None:
    """Strip parentheses, ``await`` and TypeScript assertions."""

    while node is not None and node.type in WRAPPERS and node.named_children:
        node = node.named_children[0]
    return node


def arg(args: Expression | None, position: int) -> Expression | None:
    """Positional argument; ``None`` when absent or behind a spread (``...rest``)."""

    if args is None:
        return None
    positional: list[Expression] = []
    for child in args.named_children:
        if child.type == "spread_element":
            break
        if child.type != "comment":
            positional.append(child)
    return positional[position] if -len(positional) <= position < len(positional) else None


def arguments(args: Expression | None) -> list[Expression]:
    """Read positional arguments, excluding comments."""
    return [c for c in args.named_children if c.type != "comment"] if args is not None else []


def object_property(node: Expression | None, key: str) -> Expression | None:
    """Value of ``key`` in an object literal: ``{ baseURL: x }``, ``{ "method": "PUT" }``, ``{ url }``."""

    node = unwrap(node)
    if node is None or node.type != "object":
        return None
    for child in node.named_children:
        if child.type == "pair":
            name = child.child_by_field_name("key")
            if name is not None and text(name).strip("\"'") == key:
                return child.child_by_field_name("value")
        elif child.type == "shorthand_property_identifier" and text(child) == key:
            return child
    return None


def constructor_property(constructor: Bound | None, position: int, key: str) -> Bound | None:
    """Property of an options object passed to the call that built an object."""

    if constructor is None:
        return None
    path, call = constructor
    value = object_property(arg(call.child_by_field_name("arguments"), position), key)
    return (path, value) if value is not None else None


def binding(ctx: ApiMapContext, path: str, node: Expression | None) -> Binding | None:
    """What a name (``x``) or a member (``this.x``, ``mod.x``) is bound to; SCIP first."""

    return _bind(ctx, path, node)[2] if node is not None else None


def _bind(ctx: ApiMapContext, path: str, node: Expression) -> tuple[str | None, bool, Binding | None]:
    target = node.child_by_field_name("property") if node.type == "member_expression" else node
    if target is None:
        return None, False, None
    symbol = ctx.symbol_at(path, target.start_byte, target.end_byte)
    if symbol is not None:
        site = ctx.definition_site(symbol)
        if site is not None:
            return symbol, True, ctx.syntax(site[0]).definition(site[1], site[2])
        if not is_local_symbol(symbol):
            return (
                symbol,
                False,
                None,
            )  # defined outside the project (or an unresolved import)
        # a document-local symbol without definition: the indexer gave up (`this.x` in untyped
        # JavaScript), the same-file search may still find it
    bound = node.local_binding()
    return symbol, bound is not None, bound


# ---------------------------------------------------------------------- objects


def resolve_object(ctx: ApiMapContext, path: str, node: Expression | None, depth: int = 0) -> ObjectInfo:
    """Kind, constructor and identity of the object an expression evaluates to.

    kind: qualified name of a module or export (``"axios"``, ``"express.Router"``,
        ``"@nestjs/core.NestFactory.create"``); a trailing ``()`` marks a value built by calling it
        (``"express()"``, ``"axios.create()"``). ``None`` when unknown.
    """

    node = unwrap(node)
    if node is None or depth > MAX_DEPTH:
        return None, None, None

    if node.type in NAME_NODES or node.type == "member_expression":
        followed = _follow(ctx, path, node, depth)
        if followed is not None:
            return followed
        if node.type != "member_expression":
            imported = ctx.import_table(path).get(text(node))
            return (imported, None, None) if imported is not None else (None, None, None)
        base, _, _ = resolve_object(ctx, path, node.child_by_field_name("object"), depth + 1)
        if base is not None and not base.endswith("()"):
            return f"{base}.{text(node.child_by_field_name('property'))}", None, None
        return None, None, None

    if node.type in ("call_expression", "new_expression"):
        function = node.child_by_field_name("function") or node.child_by_field_name("constructor")
        if function is not None and text(function) == "require":  # require("axios")
            module = arg(node.child_by_field_name("arguments"), 0)
            return (
                (_string(ctx, path, module, depth) if module is not None else None),
                None,
                None,
            )
        callee, _, _ = resolve_object(ctx, path, function, depth + 1)
        if callee is not None and not callee.endswith("()"):
            return f"{callee}()", (path, node), None
        return None, None, None

    if node.type == "type_annotation":  # http: HttpClient
        inner = node.named_children[0] if node.named_children else None
        kind, _, _ = resolve_object(ctx, path, inner, depth + 1)
        return (f"{kind}()" if kind and not kind.endswith("()") else kind), None, None
    if node.type in ("type_identifier", "generic_type"):
        name = node.child_by_field_name("name") if node.type == "generic_type" else node
        imported = ctx.import_table(path).get(text(name))
        return imported, None, None

    return None, None, None


def _follow(ctx: ApiMapContext, path: str, node: Expression, depth: int) -> ObjectInfo | None:
    """Object behind a project binding; ``None`` when the name is not bound in the project."""

    symbol, found, bound = _bind(ctx, path, node)
    if not found:
        return None
    key = symbol or (f"{bound[1]}:{bound[2].start_byte}" if bound is not None else None)
    if bound is None or bound[0] == "definition":
        return None, None, key
    kind, constructor, _ = resolve_object(ctx, bound[1], bound[2], depth + 1)
    return kind, constructor, key


def site_object(ctx: ApiMapContext, path: str, site: Site) -> ObjectInfo:
    """Kind of the receiver (or, for a bare call, of the called function).

    Tier A: when scip-typescript resolved the called name to a library (``node_modules`` present
    while indexing), its owner wins.
    """

    kind, constructor, identity = resolve_object(ctx, path, site.get("receiver", site["method"]))
    method = site["method"]
    tier_a = ctx.scip_owner(path, method.start_byte, method.end_byte) if "receiver" in site else None
    return tier_a or kind, constructor, identity


# ---------------------------------------------------------------------- strings


def _placeholder(expression: Expression) -> str:
    name = text(expression).rsplit(".", 1)[-1]
    return "{" + name + "}" if re.fullmatch(r"[A-Za-z_$][\w$]*", name) else "{}"


def evaluate(ctx: ApiMapContext, path: str, node: Expression | None, depth: int = 0) -> str | None:
    """String value of an expression as a template; unknown parts become ``{name}`` placeholders,
    environment variables ``{$NAME}`` (their ``|| "default"`` / ``?? "default"`` when given)."""

    node = unwrap(node)
    if node is None or depth > MAX_DEPTH:
        return None
    kind = node.type
    if kind == "string":
        return _string(ctx, path, node, depth)
    if kind == "template_string":
        parts: list[str] = []
        for child in node.named_children:
            if child.type in ("string_fragment", "escape_sequence"):
                parts.append(text(child))
            elif child.type == "template_substitution":
                expression = child.named_children[0] if child.named_children else None
                value = evaluate(ctx, path, expression, depth + 1)
                parts.append(value if value is not None else _placeholder(expression) if expression else "{}")
        return "".join(parts)
    if kind == "binary_expression":
        return _binary(ctx, path, node, depth)
    if kind == "ternary_expression":
        branches = (evaluate(ctx, path, node.child_by_field_name(f), depth + 1) for f in ("consequence", "alternative"))
        return next((value for value in branches if value is not None), None)
    if kind == "member_expression" and (env := _ENV.match(text(node))):
        return "{$" + env.group(1) + "}"
    if kind in NAME_NODES or kind == "member_expression":
        bound = binding(ctx, path, node)
        if bound is None or bound[0] != "value":
            return None
        return evaluate(ctx, bound[1], bound[2], depth + 1)
    if kind == "new_expression" and text(node.child_by_field_name("constructor")) == "URL":
        args = node.child_by_field_name("arguments")  # new URL(path, base)
        return _urljoin(
            evaluate(ctx, path, arg(args, 1), depth + 1),
            evaluate(ctx, path, arg(args, 0), depth + 1),
        )
    if kind == "call_expression" and text(node.child_by_field_name("function")) == "String":
        return evaluate(ctx, path, arg(node.child_by_field_name("arguments"), 0), depth + 1)
    return None


def _string(ctx: ApiMapContext, path: str, node: Expression, depth: int) -> str | None:
    if node.type != "string":
        return evaluate(ctx, path, node, depth + 1)
    return "".join(text(c) for c in node.named_children if c.type in ("string_fragment", "escape_sequence"))


def _binary(ctx: ApiMapContext, path: str, node: Expression, depth: int) -> str | None:
    operator = text(node.child_by_field_name("operator"))
    left = evaluate(ctx, path, node.child_by_field_name("left"), depth + 1)
    right = evaluate(ctx, path, node.child_by_field_name("right"), depth + 1)
    if operator == "+":
        if left is None and right is None:
            return None
        return (left or "{}") + (right or "{}")
    if operator in ("||", "??"):
        # process.env.X || "http://default": the default is what the code runs with locally
        if left is not None and left.startswith("{$") and right is not None:
            return right
        return left if left is not None else right
    return None


def _urljoin(base: str | None, url: str | None) -> str | None:
    if base is None or url is None:
        return url if base is None else base + "{}"
    if re.match(r"^[a-zA-Z][\w+.-]*://", url):
        return url
    if url.startswith("/"):
        host = re.match(r"^[a-zA-Z][\w+.-]*://[^/]*", base)
        return (host.group(0) if host else "") + url
    return join_url(base.rsplit("/", 1)[0] if not base.endswith("/") else base, url)
