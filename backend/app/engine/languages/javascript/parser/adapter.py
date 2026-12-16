"""Tree-sitter adapter and capture handlers for JavaScript and JSX."""

from functools import lru_cache
from pathlib import Path

import tree_sitter_javascript
from tree_sitter import Language, Node, Query

from app.engine.languages.ecmascript.parser import (
    FUNCTION_VALUE_NODE_TYPES,
    JavaScriptAttributeCaptureHandler,
    JavaScriptCallCaptureHandler,
    JavaScriptDependencyCaptureHandler,
    JavaScriptMetadataCaptureHandler,
    apply_decorators,
    apply_pending_docstring,
)
from app.engine.parser.uast import (
    BaseNodeCaptureHandler,
    BuildContext,
    LanguageAdapter,
    UASTNodeBuilder,
)


@lru_cache
def get_language() -> Language:
    """Return the cached JavaScript Tree-sitter language."""

    return Language(
        tree_sitter_javascript.language(),
    )


@lru_cache
def get_query_str() -> str:
    """Load the JavaScript UAST query."""

    query_path = Path(__file__).parent / "query.scm"

    if not query_path.is_file():
        raise RuntimeError(
            f"Cannot load JavaScript query: {query_path}",
        )

    return query_path.read_text(
        encoding="utf-8",
    )


@lru_cache
def get_query() -> Query:
    """Compile and cache the JavaScript UAST query."""

    return Query(
        get_language(),
        get_query_str(),
    )


class JavaScriptDefinitionCaptureHandler(
    BaseNodeCaptureHandler,
):
    """Build JavaScript classes and function-like definitions."""

    def __init__(self) -> None:
        super().__init__(
            capture_patterns=[
                "definition.class",
                "definition.function",
                "definition.method",
                "definition.constructor",
            ],
        )

    def create_builder(
        self,
        capture_name: str,
        ts_child: Node,
        parent_builder: UASTNodeBuilder,
        context: BuildContext,
    ) -> UASTNodeBuilder:
        """Create a definition builder and extract common metadata."""

        builder = super().create_builder(
            capture_name,
            ts_child,
            parent_builder,
            context,
        )

        name_node = self._get_name_node(ts_child)

        if name_node is not None:
            builder.set_name(
                context.get_text(name_node),
            )

        apply_pending_docstring(
            builder,
            context,
        )

        apply_decorators(
            builder,
            ts_child,
            context,
        )

        if capture_name == "definition.class":
            self._apply_base_types(
                builder,
                ts_child,
                context,
            )
        else:
            self._apply_function_metadata(
                builder,
                ts_child,
                context,
            )

        return builder

    @staticmethod
    def _get_name_node(
        ts_child: Node,
    ) -> Node | None:
        """Return the name node for declarations and class fields."""

        name_node = ts_child.child_by_field_name(
            "name",
        )

        if name_node is not None:
            return name_node

        return ts_child.child_by_field_name(
            "property",
        )

    @staticmethod
    def _apply_base_types(
        builder: UASTNodeBuilder,
        ts_child: Node,
        context: BuildContext,
    ) -> None:
        for child in ts_child.named_children:
            if child.type != "class_heritage":
                continue

            for base_node in child.named_children:
                base_type = context.get_text(
                    base_node,
                )

                if base_type is not None:
                    builder.append(
                        "base_types",
                        base_type,
                    )

    @classmethod
    def _apply_function_metadata(
        cls,
        builder: UASTNodeBuilder,
        ts_child: Node,
        context: BuildContext,
    ) -> None:
        function_node = cls._get_function_node(
            ts_child,
        )

        if function_node is not ts_child:
            name_node = cls._get_name_node(
                ts_child,
            )

            if name_node is not None:
                builder.set_name(
                    context.get_text(name_node),
                )

        if cls._contains_token(
            ts_child,
            "static",
        ):
            builder.set(
                "is_static",
                True,
            )
            builder.append(
                "modifiers",
                "static",
            )

        if cls._contains_token(
            function_node,
            "async",
        ):
            builder.set(
                "is_async",
                True,
            )
            builder.append(
                "modifiers",
                "async",
            )

        if "generator" in function_node.type or cls._contains_token(
            function_node,
            "*",
        ):
            builder.set(
                "is_generator",
                True,
            )

        for modifier in ("get", "set"):
            if cls._contains_token(
                ts_child,
                modifier,
            ):
                builder.append(
                    "modifiers",
                    modifier,
                )

    @staticmethod
    def _get_function_node(
        ts_child: Node,
    ) -> Node:
        if ts_child.type in {
            "variable_declarator",
            "field_definition",
        }:
            value_node = ts_child.child_by_field_name(
                "value",
            )

            if value_node is not None:
                return value_node

        return ts_child

    @staticmethod
    def _contains_token(
        node: Node,
        token_type: str,
    ) -> bool:
        return any(child.type == token_type for child in node.children)


class JavaScriptParameterCaptureHandler(
    BaseNodeCaptureHandler,
):
    """Build JavaScript function parameter nodes."""

    def __init__(self) -> None:
        super().__init__(
            capture_patterns="definition.parameter",
        )

    def create_builder(
        self,
        capture_name: str,
        ts_child: Node,
        parent_builder: UASTNodeBuilder,
        context: BuildContext,
    ) -> UASTNodeBuilder:
        """Extract parameter binding and default value."""

        builder = super().create_builder(
            capture_name,
            ts_child,
            parent_builder,
            context,
        )

        binding_node = self._get_binding_node(
            ts_child,
        )

        if binding_node is not None:
            builder.set_name(
                context.get_text(binding_node),
            )

        value_node = ts_child.child_by_field_name(
            "right",
        )

        if value_node is not None:
            builder.set(
                "initial_value",
                context.get_text(value_node),
            )

        return builder

    @staticmethod
    def _get_binding_node(
        ts_child: Node,
    ) -> Node | None:
        if ts_child.type in {
            "identifier",
            "object_pattern",
            "array_pattern",
        }:
            return ts_child

        left_node = ts_child.child_by_field_name(
            "left",
        )

        if left_node is not None:
            return left_node

        for child in ts_child.named_children:
            return child

        return None


class JavaScriptVariableCaptureHandler(
    BaseNodeCaptureHandler,
):
    """Classify JavaScript variable declarators and class fields."""

    def __init__(self) -> None:
        super().__init__(
            capture_patterns=[
                "definition.variable",
                "definition.field",
            ],
        )

    def create_builder(
        self,
        capture_name: str,
        ts_child: Node,
        parent_builder: UASTNodeBuilder,
        context: BuildContext,
    ) -> UASTNodeBuilder:
        """Build a function, constant, variable, field or field method."""

        effective_capture_name = self._resolve_definition_capture(
            ts_child,
            capture_name,
        )

        builder = UASTNodeBuilder.from_ts_node(
            ts_child,
            effective_capture_name,
        )
        builder.set_parent_id(
            parent_builder.id,
        )

        name_node = self._get_name_node(
            ts_child,
        )

        if name_node is not None:
            builder.set_name(
                context.get_text(name_node),
            )

        value_node = ts_child.child_by_field_name(
            "value",
        )

        if effective_capture_name in {
            "definition.function",
            "definition.method",
        }:
            JavaScriptDefinitionCaptureHandler._apply_function_metadata(
                builder,
                ts_child,
                context,
            )
        elif value_node is not None:
            builder.set(
                "initial_value",
                context.get_text(value_node),
            )

        return builder

    @classmethod
    def _resolve_definition_capture(
        cls,
        ts_child: Node,
        original_capture_name: str,
    ) -> str:
        """Resolve the semantic definition kind from the initializer."""

        value_node = ts_child.child_by_field_name(
            "value",
        )

        if value_node is not None and value_node.type in FUNCTION_VALUE_NODE_TYPES:
            if ts_child.type == "field_definition":
                return "definition.method"

            return "definition.function"

        if ts_child.type == "field_definition":
            return "definition.field"

        if cls._is_const_declaration(ts_child):
            return "definition.constant"

        return original_capture_name

    @staticmethod
    def _get_name_node(
        ts_child: Node,
    ) -> Node | None:
        """Return the binding/property node representing the name."""

        name_node = ts_child.child_by_field_name(
            "name",
        )

        if name_node is not None:
            return name_node

        return ts_child.child_by_field_name(
            "property",
        )

    @staticmethod
    def _is_const_declaration(
        ts_child: Node,
    ) -> bool:
        """Return whether a variable declarator belongs to const."""

        parent = ts_child.parent

        if parent is None or parent.type != "lexical_declaration":
            return False

        return any(child.type == "const" for child in parent.children)


class JavaScriptAdapter(LanguageAdapter):
    """Convert JavaScript and JSX captures into UAST nodes."""

    def __init__(self) -> None:
        super().__init__(
            language_name="javascript",
            query=get_query(),
            handlers=[
                JavaScriptMetadataCaptureHandler(),
                JavaScriptDependencyCaptureHandler(),
                JavaScriptParameterCaptureHandler(),
                JavaScriptVariableCaptureHandler(),
                JavaScriptDefinitionCaptureHandler(),
                JavaScriptCallCaptureHandler(),
                JavaScriptAttributeCaptureHandler(),
            ],
            capture_priorities={
                "definition.constructor": 1,
                "dependency.import": 2,
                "definition.method": 3,
                "definition.function": 4,
                "definition.constant": 5,
                "definition.field": 6,
                "definition.variable": 7,
                "definition.parameter": 8,
                "reference.call": 20,
                "reference.attribute": 30,
            },
        )


@lru_cache
def get_adapter() -> LanguageAdapter:
    """Return the cached JavaScript adapter."""

    return JavaScriptAdapter()
