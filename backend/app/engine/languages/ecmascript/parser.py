"""Capture handlers shared by JavaScript, TypeScript and TSX."""

from tree_sitter import Node

from app.engine.parser.uast import BaseMetadataCaptureHandler, BaseNodeCaptureHandler, BuildContext, UASTNodeBuilder

_PENDING_DOC_KEY = "javascript.pending_doc"

FUNCTION_VALUE_NODE_TYPES = {
    "arrow_function",
    "function_expression",
    "generator_function",
}


def apply_pending_docstring(
    builder: UASTNodeBuilder,
    context: BuildContext,
) -> None:
    """Attach a pending JSDoc comment to its declaration."""
    docstring = context.current_scope.pending_metadata.pop(
        _PENDING_DOC_KEY,
        None,
    )

    if isinstance(docstring, str):
        builder.set_docstring(
            docstring,
        )


def _strip_string_quotes(value: str) -> str:
    """Remove matching JavaScript string delimiters."""

    if len(value) < 2:
        return value

    quote = value[0]

    if quote in {"'", '"', "`"} and value[-1] == quote:
        return value[1:-1]

    return value


_CLASS_MEMBER_TYPES = {
    "method_definition",
    "public_field_definition",
    "field_definition",
    "abstract_method_signature",
}


def apply_decorators(
    builder: UASTNodeBuilder,
    ts_child: Node,
    context: BuildContext,
) -> None:
    """Append the decorators of a class or class member to ``decorators``, as text.

    Tree-sitter keeps decorators outside the node they decorate: a class member's are its
    preceding siblings in ``class_body``, an exported class's are children of the
    ``export_statement``. They stay ordinary nodes of the tree, so the calls inside them are
    still converted to ``CallNode`` (call graph references are unchanged).
    """

    decorator_nodes: list[Node] = [child for child in ts_child.children if child.type == "decorator"]

    if ts_child.type in _CLASS_MEMBER_TYPES:
        preceding: list[Node] = []
        sibling = ts_child.prev_named_sibling
        while sibling is not None and sibling.type in {"decorator", "comment"}:
            if sibling.type == "decorator":
                preceding.append(sibling)
            sibling = sibling.prev_named_sibling
        decorator_nodes = list(reversed(preceding)) + decorator_nodes

    parent = ts_child.parent
    if parent is not None and parent.type == "export_statement":
        decorator_nodes = [child for child in parent.children if child.type == "decorator"] + decorator_nodes

    for decorator in decorator_nodes:
        text = context.get_text(decorator)
        if text is not None:
            builder.append("decorators", text.strip())


class JavaScriptMetadataCaptureHandler(
    BaseMetadataCaptureHandler,
):
    """Handle metadata requiring JavaScript sibling context."""

    def handle_docstring(
        self,
        ts_child: Node,
        parent_builder: UASTNodeBuilder,
        context: BuildContext,
    ) -> bool | UASTNodeBuilder:
        """Store a JSDoc comment for the following definition."""

        del parent_builder

        docstring = context.get_text(ts_child)

        if docstring is None:
            return False

        context.current_scope.pending_metadata[_PENDING_DOC_KEY] = docstring

        return True


class JavaScriptDependencyCaptureHandler(
    BaseNodeCaptureHandler,
):
    """Build ES module and CommonJS dependencies."""

    def __init__(self) -> None:
        super().__init__(
            capture_patterns="dependency.import",
        )

    def create_builder(
        self,
        capture_name: str,
        ts_child: Node,
        parent_builder: UASTNodeBuilder,
        context: BuildContext,
    ) -> UASTNodeBuilder:
        """Extract the imported module path."""

        builder = super().create_builder(
            capture_name,
            ts_child,
            parent_builder,
            context,
        )

        source_node = ts_child.child_by_field_name(
            "source",
        )

        if source_node is None and ts_child.type == "call_expression":
            arguments_node = ts_child.child_by_field_name(
                "arguments",
            )

            if arguments_node is not None:
                source_node = next(
                    (child for child in arguments_node.named_children if child.type == "string"),
                    None,
                )

        if source_node is None:
            return builder

        source_text = context.get_text(
            source_node,
        )

        if source_text is None:
            return builder

        module_path = _strip_string_quotes(
            source_text,
        )

        builder.set(
            "module_path",
            module_path,
        )
        builder.set_name(
            module_path,
        )

        if ts_child.type == "import_statement":
            self._apply_import_clause(builder, ts_child, module_path, context)
        elif ts_child.type == "call_expression":
            self._apply_require_binding(builder, ts_child, module_path, context)

        return builder

    @staticmethod
    def _apply_import_clause(
        builder: UASTNodeBuilder,
        ts_child: Node,
        module_path: str,
        context: BuildContext,
    ) -> None:
        """Names an ES import binds, with the same convention as Python's ImportNode.

        ``import x from "m"``          -> imported_names=["default"], alias={"default": "x"}
        ``import { a, b as c } from``  -> imported_names=["a", "b"], alias={"b": "c"}
        ``import * as ns from "m"``    -> module form: imported_names=[], alias={"m": "ns"}
        """

        clause = next(
            (child for child in ts_child.children if child.type == "import_clause"),
            None,
        )
        if clause is None:
            return
        alias_map = builder.attributes_map.setdefault("alias", {})
        for child in clause.named_children:
            if child.type == "identifier":
                builder.append("imported_names", "default")
                alias_map["default"] = context.get_text(child)
            elif child.type == "namespace_import":
                local = next((c for c in child.named_children if c.type == "identifier"), None)
                if local is not None:
                    alias_map[module_path] = context.get_text(local)
            elif child.type == "named_imports":
                for specifier in child.named_children:
                    name_node = specifier.child_by_field_name("name")
                    if specifier.type != "import_specifier" or name_node is None:
                        continue
                    name = context.get_text(name_node)
                    if name is None:
                        continue
                    builder.append("imported_names", name)
                    alias = specifier.child_by_field_name("alias")
                    if alias is not None:
                        alias_map[name] = context.get_text(alias)

    @staticmethod
    def _apply_require_binding(
        builder: UASTNodeBuilder,
        ts_child: Node,
        module_path: str,
        context: BuildContext,
    ) -> None:
        """``const x = require("m")`` is the module form, ``const { a, b: c } = require("m")``
        imports names."""

        declarator = ts_child.parent
        if declarator is None or declarator.type != "variable_declarator":
            return
        name_node = declarator.child_by_field_name("name")
        if name_node is None:
            return
        alias_map = builder.attributes_map.setdefault("alias", {})
        if name_node.type == "identifier":
            alias_map[module_path] = context.get_text(name_node)
            return
        if name_node.type != "object_pattern":
            return
        for prop in name_node.named_children:
            if prop.type == "shorthand_property_identifier_pattern":
                if (text := context.get_text(prop)) is not None:
                    builder.append("imported_names", text)
            elif prop.type == "pair_pattern":
                key_node = prop.child_by_field_name("key")
                key = context.get_text(key_node) if key_node is not None else None
                value = prop.child_by_field_name("value")
                if key is None:
                    continue
                builder.append("imported_names", key)
                if value is not None and value.type == "identifier":
                    alias_map[key] = context.get_text(value)


class JavaScriptCallCaptureHandler(
    BaseNodeCaptureHandler,
):
    """Build function, member and constructor calls."""

    def __init__(self) -> None:
        super().__init__(
            capture_patterns="reference.call",
        )

    def create_builder(
        self,
        capture_name: str,
        ts_child: Node,
        parent_builder: UASTNodeBuilder,
        context: BuildContext,
    ) -> UASTNodeBuilder:
        """Extract callable name and receiver subject."""

        builder = super().create_builder(
            capture_name,
            ts_child,
            parent_builder,
            context,
        )

        callable_node = ts_child.child_by_field_name(
            "function",
        )

        if callable_node is None:
            callable_node = ts_child.child_by_field_name(
                "constructor",
            )

        if callable_node is None:
            return builder

        self._apply_callable(
            builder,
            callable_node,
            context,
        )

        return builder

    @staticmethod
    def _apply_callable(
        builder: UASTNodeBuilder,
        callable_node: Node,
        context: BuildContext,
    ) -> None:
        while callable_node.type == "parenthesized_expression":
            named = callable_node.named_children
            if named:
                callable_node = named[0]
            else:
                break

        if callable_node.type == "member_expression":
            subject_node = callable_node.child_by_field_name(
                "object",
            )
            name_node = callable_node.child_by_field_name(
                "property",
            )

            if subject_node is not None:
                builder.set(
                    "subject",
                    context.get_text(subject_node),
                )

            if name_node is not None:
                builder.set_name(
                    context.get_text(name_node),
                )

            return

        if callable_node.type == "subscript_expression":
            subject_node = callable_node.child_by_field_name(
                "object",
            )
            index_node = callable_node.child_by_field_name(
                "index",
            )

            if subject_node is not None:
                builder.set(
                    "subject",
                    context.get_text(subject_node),
                )

            if index_node is not None:
                index_text = context.get_text(index_node)
                if index_text is not None:
                    builder.set_name(index_text[:256] if len(index_text) > 256 else index_text)

            return

        if callable_node.type in {
            "function_expression",
            "function",
            "generator_function",
            "arrow_function",
        }:
            fn_name_node = callable_node.child_by_field_name("name")
            if fn_name_node is not None:
                builder.set_name(context.get_text(fn_name_node))
            else:
                builder.set_name("<anonymous>")
            return

        name_text = context.get_text(callable_node)
        if name_text is not None:
            builder.set_name(name_text[:256] if len(name_text) > 256 else name_text)


class JavaScriptAttributeCaptureHandler(
    BaseNodeCaptureHandler,
):
    """Build JavaScript attribute-access references."""

    def __init__(self) -> None:
        super().__init__(
            capture_patterns="reference.attribute",
        )

    def create_builder(
        self,
        capture_name: str,
        ts_child: Node,
        parent_builder: UASTNodeBuilder,
        context: BuildContext,
    ) -> UASTNodeBuilder:
        """Extract attribute name and receiver metadata."""

        builder = super().create_builder(
            capture_name,
            ts_child,
            parent_builder,
            context,
        )

        subject_node = ts_child.child_by_field_name(
            "object",
        )

        name_node = ts_child.child_by_field_name(
            "property",
        )

        if name_node is None:
            name_node = ts_child.child_by_field_name(
                "index",
            )

        if subject_node is not None:
            builder.set_metadata(
                "subject",
                context.get_text(subject_node),
            )

        if name_node is not None:
            name_text = context.get_text(name_node)
            if name_text is not None:
                builder.set_name(name_text[:256] if len(name_text) > 256 else name_text)

        return builder
