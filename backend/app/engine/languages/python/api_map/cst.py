"""Resolve stored expressions through local bindings and project SCIP symbols."""

from __future__ import annotations

import re

from app.engine.api_map.context import ApiMapContext
from app.engine.api_map.handlers.rest_api_handler import join_url
from app.engine.api_map.syntax import Binding, Expression
from app.engine.api_map.syntax import Site as Site
from app.engine.scip.reader.symbol import is_local_symbol

type Bound = tuple[str, Expression]

type ObjectInfo = tuple[str | None, Bound | None, str | None]
"""``(kind, constructor, key)``, see :func:`resolve_object`."""

MAX_DEPTH = 8
"""Bound on every recursive resolution; it also cuts cycles such as ``A = B; B = A``."""

INSTANCE_FACTORIES = {"requests.session": "requests.Session"}
"""Functions returning an instance of a known class."""

ENV_GETTERS = frozenset({"os.getenv", "os.environ.get", "os.environ.setdefault"})
URL_JOINS = frozenset({"urllib.parse.urljoin", "urlparse.urljoin"})


def text(node: Expression | None) -> str:
    """Decode an operand directly from its source span."""
    return node.text.decode("utf-8", errors="replace") if node is not None else ""


def arg(args: Expression | None, position: int | None, keyword: str) -> Expression | None:
    """Argument passed by ``keyword``, else at ``position``.

    ``None`` when absent, or when a ``*args`` makes positions unreliable (``**kwargs`` does not).
    """

    if args is None:
        return None
    positional: list[Expression] = []
    unpacked = False
    for child in args.named_children:
        if child.type == "keyword_argument":
            if text(child.child_by_field_name("name")) == keyword:
                return child.child_by_field_name("value")
        elif child.type == "list_splat":
            unpacked = True
        elif child.type not in ("comment", "dictionary_splat"):
            positional.append(child)
    if position is None or unpacked or position >= len(positional):
        return None
    return positional[position]


def constructor_arg(constructor: Bound | None, keyword: str) -> Bound | None:
    """Keyword argument of the call that built an object, with the call's file."""

    if constructor is None:
        return None
    path, call = constructor
    value = arg(call.child_by_field_name("arguments"), None, keyword)
    return (path, value) if value is not None else None


def binding(ctx: ApiMapContext, path: str, node: Expression | None) -> Binding | None:
    """What a name (``x``) or an attribute (``self.x``, ``module.x``) is bound to.

    SCIP is authoritative when it has an occurrence for the name: its definition site, or
    nothing for names defined outside the project. Without one, same-file bindings are searched.
    """

    return _bind(ctx, path, node)[2] if node is not None else None


def _bind(ctx: ApiMapContext, path: str, node: Expression) -> tuple[str | None, bool, Binding | None]:
    """``(symbol, resolved, binding)``; ``resolved`` is False when nothing could tell."""

    target = node.child_by_field_name("attribute") if node.type == "attribute" else node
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

    kind: qualified name of a module or class (``"httpx"``, ``"fastapi.APIRouter"``); a trailing
        ``()`` marks an instance (``"fastapi.APIRouter()"``). ``None`` when unknown.
    constructor: the call that built the instance, to read ``prefix=`` / ``base_url=``.
    key: identity shared by every reference to the object - its SCIP symbol when it has one -
        so a router decorated in one file and included in another is the same router.
    """

    if node is None or depth > MAX_DEPTH:
        return None, None, None
    if node.type in ("parenthesized_expression", "await"):
        return resolve_object(
            ctx,
            path,
            node.named_children[0] if node.named_children else None,
            depth + 1,
        )

    if node.type in ("identifier", "attribute"):
        followed = _follow(ctx, path, node, depth)
        if followed is not None:
            return followed
        if node.type == "identifier":
            imported = ctx.import_table(path).get(text(node))
            return (imported, None, None) if imported is not None else (None, None, None)
        base, _, _ = resolve_object(ctx, path, node.child_by_field_name("object"), depth + 1)
        if base is not None and not base.endswith("()"):
            return f"{base}.{text(node.child_by_field_name('attribute'))}", None, None
        return None, None, None

    if node.type == "call":
        callee, _, _ = resolve_object(ctx, path, node.child_by_field_name("function"), depth + 1)
        callee = INSTANCE_FACTORIES.get(callee or "", callee)
        if callee is not None and not callee.endswith("()"):
            return f"{callee}()", (path, node), None
        return None, None, None

    if node.type == "type":  # annotation `client: httpx.Client`
        inner = node.named_children[0] if node.named_children else None
        kind, _, _ = resolve_object(ctx, path, inner, depth + 1)
        return (f"{kind}()" if kind and not kind.endswith("()") else kind), None, None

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
    """Tier A kind when SCIP knows the called name, Tier B for everything else.

    For a bare call (pattern 2) the kind is the qualname of the called function itself
    (``urllib.request.urlopen``); frameworks tell the two apart with ``"receiver" in site``.
    """

    kind, constructor, identity = resolve_object(ctx, path, site.get("receiver", site["method"]))
    method = site["method"]
    tier_a = ctx.scip_owner(path, method.start_byte, method.end_byte) if "receiver" in site else None
    return tier_a or kind, constructor, identity


# ---------------------------------------------------------------------- strings


def _placeholder(expression: Expression) -> str:
    name = text(expression).rsplit(".", 1)[-1]
    return "{" + name + "}" if re.fullmatch(r"[A-Za-z_]\w*", name) else "{}"


def evaluate(ctx: ApiMapContext, path: str, node: Expression | None, depth: int = 0) -> str | None:
    """String value of an expression as a template; unknown parts become ``{name}`` placeholders.

    ``None`` when nothing at all is known (a bare parameter, the result of an arbitrary call).
    """

    if node is None or depth > MAX_DEPTH:
        return None
    kind = node.type
    if kind == "string":
        return _string(ctx, path, node, depth)
    if kind == "concatenated_string":
        return "".join(evaluate(ctx, path, part, depth + 1) or "{}" for part in node.named_children)
    if kind == "binary_operator":
        return _binary(ctx, path, node, depth)
    if kind == "parenthesized_expression":
        return evaluate(
            ctx,
            path,
            node.named_children[0] if node.named_children else None,
            depth + 1,
        )
    if kind == "conditional_expression":  # `a if c else b`: the first branch that is known
        branches = (evaluate(ctx, path, child, depth + 1) for child in node.named_children[::2])
        return next((value for value in branches if value is not None), None)
    if kind in ("identifier", "attribute"):
        bound = binding(ctx, path, node)
        if bound is None or bound[0] != "value":
            return None
        return evaluate(ctx, bound[1], bound[2], depth + 1)
    if kind == "call":
        return _call(ctx, path, node, depth)
    if kind == "subscript":  # os.environ["X"]
        value, _, _ = resolve_object(ctx, path, node.child_by_field_name("value"), depth + 1)
        if value == "os.environ":
            name = evaluate(ctx, path, node.child_by_field_name("subscript"), depth + 1)
            return "{$" + name + "}" if name else None
    return None


def _string(ctx: ApiMapContext, path: str, node: Expression, depth: int) -> str:
    parts: list[str] = []
    for child in node.named_children:
        if child.type in ("string_content", "escape_sequence"):
            parts.append(text(child))
        elif child.type == "interpolation":
            expression = child.child_by_field_name("expression")
            if expression is None:
                parts.append("{}")
                continue
            parts.append(evaluate(ctx, path, expression, depth + 1) or _placeholder(expression))
    return "".join(parts)


def _binary(ctx: ApiMapContext, path: str, node: Expression, depth: int) -> str | None:
    operator = node.child_by_field_name("operator")
    left = evaluate(ctx, path, node.child_by_field_name("left"), depth + 1)
    if operator is not None and operator.type == "+":
        right = evaluate(ctx, path, node.child_by_field_name("right"), depth + 1)
        if left is None and right is None:
            return None
        return (left or "{}") + (right or "{}")
    if operator is not None and operator.type == "%" and left is not None:
        return re.sub(r"%(?:\([^)]*\))?[-+ #0]*\d*(?:\.\d+)?[sdifr]", "{}", left)
    return None


def _call(ctx: ApiMapContext, path: str, node: Expression, depth: int) -> str | None:
    function = node.child_by_field_name("function")
    args = node.child_by_field_name("arguments")
    if function is None:
        return None

    if function.type == "attribute" and text(function.child_by_field_name("attribute")) == "format":
        base = evaluate(ctx, path, function.child_by_field_name("object"), depth + 1)
        if base is None:
            return None
        return re.sub(
            r"\{([^{}]*)\}",
            lambda m: "{" + m.group(1) + "}" if m.group(1).isidentifier() else "{}",
            base,
        )

    name = text(function)
    if name == "str":
        return evaluate(ctx, path, arg(args, 0, "object"), depth + 1)

    callee, _, _ = resolve_object(ctx, path, function, depth + 1)
    if callee in ENV_GETTERS:
        default = evaluate(ctx, path, arg(args, 1, "default"), depth + 1)
        if default is not None:
            return default
        env = evaluate(ctx, path, arg(args, 0, "key"), depth + 1)
        return "{$" + env + "}" if env else None
    if callee in URL_JOINS:
        return _urljoin(
            evaluate(ctx, path, arg(args, 0, "base"), depth + 1),
            evaluate(ctx, path, arg(args, 1, "url"), depth + 1),
        )
    if name == "Field" or (callee or "").endswith(".Field"):  # pydantic field with a default
        return evaluate(ctx, path, arg(args, 0, "default"), depth + 1)
    return None


def _urljoin(base: str | None, url: str | None) -> str | None:
    """RFC 3986 merge, enough for templates: an absolute-path reference keeps only the host."""

    if base is None or url is None:
        return url if base is None else base + "{}"
    if re.match(r"^[a-zA-Z][\w+.-]*://", url):
        return url
    if url.startswith("/"):
        host = re.match(r"^[a-zA-Z][\w+.-]*://[^/]*", base)
        return (host.group(0) if host else "") + url
    return join_url(base.rsplit("/", 1)[0] if not base.endswith("/") else base, url)
