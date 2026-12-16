from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any, Self

from neomodel import (
    ArrayProperty,
    BooleanProperty,
    DateTimeProperty,
    IntegerProperty,
    JSONProperty,
    RelationshipFrom,
    RelationshipManager,
    RelationshipTo,
    StringProperty,
    StructuredNode,
)

import app.infra.neo4j  # noqa: F401  (connects neomodel to the shared driver)
from app.engine.parser.uast import (
    AttributeAccessNode,
    CallNode,
    DefinitionNode,
    ExportNode,
    FunctionNode,
    ImportNode,
    TypeDefinitionNode,
    TypeReferenceNode,
    UASTNode,
    VariableNode,
)
from app.engine.parser.uast.signature import extract_node_signature


class RootStatus(StrEnum):
    """Lifecycle states of a single indexed graph."""

    BUILDING = "BUILDING"
    PUBLISHING = "PUBLISHING"
    ACTIVE = "ACTIVE"
    RETIRED = "RETIRED"
    FAILED = "FAILED"


class ProjectNodeModel(StructuredNode):
    """Only an ACTIVE root has the positive SQL project ID. Other UIDs are temporary."""

    __label__ = "Project"

    uid: int = IntegerProperty(required=True, unique_index=True)  # type: ignore[assignment]

    name: str = StringProperty()  # type: ignore[assignment]

    commit_hash: str = StringProperty(required=True)  # type: ignore[assignment]
    indexing_job_id: int = IntegerProperty(required=True)  # type: ignore[assignment]
    status: str = StringProperty(required=True, choices={s.value: s.name for s in RootStatus})  # type: ignore[assignment]
    started_at: datetime = DateTimeProperty(required=True)  # type: ignore[assignment]
    published_at: datetime | None = DateTimeProperty()  # type: ignore[assignment]
    retired_at: datetime | None = DateTimeProperty()  # type: ignore[assignment]
    failed_at: datetime | None = DateTimeProperty()  # type: ignore[assignment]

    relative_path: str = StringProperty()  # type: ignore[assignment]
    """path from repository root"""

    files: RelationshipManager = RelationshipTo("FileNodeModel", "INCLUDES")  # type: ignore[assignment]

    # owned API nodes, written by app/engine/api_map
    api_endpoints: RelationshipManager = RelationshipTo(  # type: ignore[assignment]
        "ApiEndpointNodeModel", "EXPOSES_API"
    )
    api_calls: RelationshipManager = RelationshipTo("ApiCallNodeModel", "HAS_API_CALL")  # type: ignore[assignment]


class FileNodeModel(StructuredNode):
    __label__ = "File"

    uid: str = StringProperty(required=True, unique_index=True)  # type: ignore[assignment]

    name: str = StringProperty()  # type: ignore[assignment]
    """file name"""

    relative_path: str | None = StringProperty()  # type: ignore[assignment]
    """path from project root"""

    source_code_key: str | None = StringProperty()  # type: ignore[assignment]
    """S3 key if source code was saved on S3"""

    children: RelationshipManager = RelationshipTo("UASTNodeModel", "DECLARE")  # type: ignore[assignment]
    project: RelationshipManager = RelationshipFrom("ProjectNodeModel", "INCLUDES")  # type: ignore[assignment]


class UASTNodeModel(StructuredNode):
    """
    Map from UASTNode
    app/engine/parser/uast/node.py
    """

    __label__ = "Node"
    uid: str = StringProperty(required=True, unique_index=True)  # type: ignore[assignment]

    file_node_uid: str = StringProperty()  # type: ignore[assignment]
    """UID of file node contain this node"""

    node_type: str = StringProperty()  # type: ignore[assignment]
    name: str | None = StringProperty()  # type: ignore[assignment]

    start_byte: int = IntegerProperty()  # type: ignore[assignment]
    end_byte: int = IntegerProperty()  # type: ignore[assignment]

    start_row: int = IntegerProperty()  # type: ignore[assignment]
    start_column: int = IntegerProperty()  # type: ignore[assignment]
    end_row: int = IntegerProperty()  # type: ignore[assignment]
    end_column: int = IntegerProperty()  # type: ignore[assignment]

    docstring: str | None = StringProperty()  # type: ignore[assignment]
    signature: str | None = StringProperty()  # type: ignore[assignment]
    summary: str | None = StringProperty()  # type: ignore[assignment]

    metadata: dict | None = JSONProperty()  # type: ignore[assignment]

    children: RelationshipManager = RelationshipTo("UASTNodeModel", "PARENT_OF")  # type: ignore[assignment]
    parent: RelationshipManager = RelationshipFrom("UASTNodeModel", "PARENT_OF")  # type: ignore[assignment]

    # call graph edges, written by app/engine/graph/build.py
    references: RelationshipManager = RelationshipTo("UASTNodeModel", "REFERENCE_TO")  # type: ignore[assignment]
    referenced_by: RelationshipManager = RelationshipFrom(  # type: ignore[assignment]
        "UASTNodeModel", "REFERENCE_TO"
    )

    # API anchors, written by app/engine/api_map
    handled_endpoints: RelationshipManager = RelationshipTo(  # type: ignore[assignment]
        "ApiEndpointNodeModel", "HANDLES_API"
    )
    """Endpoints this node is the handler of."""
    api_calls: RelationshipManager = RelationshipTo(  # type: ignore[assignment]
        "ApiCallNodeModel", "MAKES_API_CALL"
    )
    """API calls made at this node, in practice a ``Call`` node."""

    @classmethod
    def extract_kwargs(cls, uast_node: UASTNode) -> dict[str, Any]:
        """Extracts node attributes from a UASTNode into a keyword dictionary for model creation.

        Args:
            uast_node (UASTNode): The source UAST node.

        Returns:
            dict[str, Any]: Dictionary of node properties for Neo4j persistence.
        """
        signature: str | None = None
        if isinstance(uast_node, (FunctionNode, TypeDefinitionNode)):
            signature = extract_node_signature(uast_node)

        name = uast_node.name
        if name is not None and len(name) > 500:
            name = name[:500]

        return {
            "uid": uast_node.id,
            "node_type": uast_node.node_type,
            "name": name,
            "start_byte": uast_node.start_byte,
            "end_byte": uast_node.end_byte,
            "start_row": uast_node.start_point[0],
            "start_column": uast_node.start_point[1],
            "end_row": uast_node.end_point[0],
            "end_column": uast_node.end_point[1],
            "docstring": uast_node.docstring,
            "signature": signature,
            "summary": None,
            "metadata": uast_node.metadata,
        }

    @classmethod
    def from_uast(cls, uast_node: UASTNode) -> Self:
        """
        This method not build recursive children and relationship.
        Args:
            uast_node: UASTNode
        Returns:
            Instance of This class
        """
        return cls(**cls.extract_kwargs(uast_node))

    def pre_save(self) -> None:
        """Sanitize properties before persistence to guard Neo4j index limits."""
        if self.name is not None and len(self.name) > 500:
            self.name = self.name[:500]


class DefinitionNodeModel(UASTNodeModel):
    __label__ = "Definition"

    visibility: str = StringProperty()  # type: ignore[assignment]
    modifiers: list[str] = ArrayProperty(StringProperty())  # type: ignore[assignment]
    decorators: list[str] = ArrayProperty(StringProperty())  # type: ignore[assignment]

    @classmethod
    def extract_kwargs(cls, uast_node: UASTNode) -> dict:
        assert isinstance(uast_node, DefinitionNode)
        return super().extract_kwargs(uast_node) | {
            "visibility": uast_node.visibility,
            "modifiers": uast_node.modifiers,
            "decorators": uast_node.decorators,
        }

    def __init__(self, *args: Any, **kwargs: Any):
        if type(self) is DefinitionNodeModel:
            raise TypeError("DefinitionNodeModel is an abstract class")

        super().__init__(*args, **kwargs)


class TypeDefinitionNodeModel(DefinitionNodeModel):
    __label__ = "TypeDefinition"

    kind: str = StringProperty()  # type: ignore[assignment]
    base_types: list[str] = ArrayProperty(StringProperty())  # type: ignore[assignment]
    enum_values: list[str] = ArrayProperty(StringProperty())  # type: ignore[assignment]
    is_abstract: bool = BooleanProperty()  # type: ignore[assignment]

    @classmethod
    def extract_kwargs(cls, uast_node: UASTNode) -> dict:
        assert isinstance(uast_node, TypeDefinitionNode)
        return super().extract_kwargs(uast_node) | {
            "kind": uast_node.kind,
            "base_types": uast_node.base_types,
            "enum_values": uast_node.enum_values,
            "is_abstract": uast_node.is_abstract,
        }


class FunctionNodeModel(DefinitionNodeModel):
    __label__ = "Function"

    kind: str = StringProperty()  # type: ignore[assignment]
    return_type: str = StringProperty()  # type: ignore[assignment]
    is_async: bool = BooleanProperty()  # type: ignore[assignment]
    is_generator: bool = BooleanProperty()  # type: ignore[assignment]
    is_static: bool = BooleanProperty()  # type: ignore[assignment]
    is_abstract: bool = BooleanProperty()  # type: ignore[assignment]
    is_override: bool = BooleanProperty()  # type: ignore[assignment]

    @classmethod
    def extract_kwargs(cls, uast_node: UASTNode) -> dict:
        assert isinstance(uast_node, FunctionNode)
        return super().extract_kwargs(uast_node) | {
            "kind": uast_node.kind,
            "return_type": uast_node.return_type,
            "is_async": uast_node.is_async,
            "is_generator": uast_node.is_generator,
            "is_static": uast_node.is_static,
            "is_abstract": uast_node.is_abstract,
            "is_override": uast_node.is_override,
        }


class VariableNodeModel(DefinitionNodeModel):
    __label__ = "Variable"

    kind: str = StringProperty(required=True)  # type: ignore[assignment]

    data_type: str | None = StringProperty()  # type: ignore[assignment]
    initial_value: str | None = StringProperty()  # type: ignore[assignment]

    @classmethod
    def extract_kwargs(cls, uast_node: UASTNode) -> dict:
        assert isinstance(uast_node, VariableNode)
        return super().extract_kwargs(uast_node) | {
            "kind": uast_node.kind,
            "data_type": uast_node.data_type,
            "initial_value": uast_node.initial_value,
        }


class DependencyNodeModel(UASTNodeModel):
    __label__ = "Dependency"

    def __init__(self, *args: Any, **kwargs: Any):
        if type(self) is DependencyNodeModel:
            raise TypeError("DependencyNodeModel is an abstract class")
        super().__init__(*args, **kwargs)


class ImportNodeModel(DependencyNodeModel):
    __label__ = "Import"

    module_path: str = StringProperty()  # type: ignore[assignment]
    imported_names: list[str] = ArrayProperty(StringProperty())  # type: ignore[assignment]
    alias: dict[str, str] = JSONProperty()  # type: ignore[assignment]

    @classmethod
    def extract_kwargs(cls, uast_node: UASTNode) -> dict:
        assert isinstance(uast_node, ImportNode)
        return super().extract_kwargs(uast_node) | {
            "module_path": uast_node.module_path,
            "imported_names": uast_node.imported_names,
            "alias": uast_node.alias,
        }


class ExportNodeModel(DependencyNodeModel):
    __label__ = "Export"

    exported_names: list[str] = ArrayProperty(StringProperty())  # type: ignore[assignment]
    alias: dict[str, str] = JSONProperty()  # type: ignore[assignment]

    @classmethod
    def extract_kwargs(cls, uast_node: UASTNode) -> dict:
        assert isinstance(uast_node, ExportNode)
        return super().extract_kwargs(uast_node) | {
            "exported_names": uast_node.exported_names,
            "alias": uast_node.alias,
        }


class ReferenceNodeModel(UASTNodeModel):
    __label__ = "Reference"

    def __init__(self, *args: Any, **kwargs: Any):
        if type(self) is ReferenceNodeModel:
            raise TypeError("ReferenceNodeModel is an abstract class")
        super().__init__(*args, **kwargs)


class CallNodeModel(ReferenceNodeModel):
    __label__ = "Call"

    subject: str | None = StringProperty()  # type: ignore[assignment]

    @classmethod
    def extract_kwargs(cls, uast_node: UASTNode) -> dict:
        assert isinstance(uast_node, CallNode)
        return super().extract_kwargs(uast_node) | {
            "subject": uast_node.subject,
        }


class AttributeAccessNodeModel(ReferenceNodeModel):
    __label__ = "AttributeAccess"


class TypeReferenceNodeModel(ReferenceNodeModel):
    __label__ = "TypeReference"

    namespace: str = StringProperty()  # type: ignore[assignment]

    type_arguments: list[str] = ArrayProperty(StringProperty())  # type: ignore[assignment]
    """For generic type"""

    @classmethod
    def extract_kwargs(cls, uast_node: UASTNode) -> dict:
        assert isinstance(uast_node, TypeReferenceNode)
        return super().extract_kwargs(uast_node) | {
            "namespace": uast_node.namespace,
            "type_arguments": uast_node.type_arguments,
        }


type UAST_NODE_MODEL_TYPE = (
    UASTNodeModel
    | DefinitionNodeModel
    | TypeDefinitionNodeModel
    | FunctionNodeModel
    | VariableNodeModel
    | DependencyNodeModel
    | ImportNodeModel
    | ExportNodeModel
    | ReferenceNodeModel
    | CallNodeModel
    | AttributeAccessNodeModel
    | TypeReferenceNodeModel
)

_MODEL_BY_NODE_TYPE: dict[type[UASTNode], type[UAST_NODE_MODEL_TYPE]] = {
    TypeDefinitionNode: TypeDefinitionNodeModel,
    FunctionNode: FunctionNodeModel,
    VariableNode: VariableNodeModel,
    ImportNode: ImportNodeModel,
    ExportNode: ExportNodeModel,
    CallNode: CallNodeModel,
    AttributeAccessNode: AttributeAccessNodeModel,
    TypeReferenceNode: TypeReferenceNodeModel,
}


def get_model_cls_for_uast_node(uast_node: UASTNode) -> type[UAST_NODE_MODEL_TYPE]:
    """
    Get Model class for uast node.
    Args:
        uast_node:

    Returns:
        type of Neo4jModel
    """
    return _MODEL_BY_NODE_TYPE[type(uast_node)]


class ApiNodeModel(StructuredNode):
    """Base of every API node. Abstract.

    Classes are split by role first, then by protocol: ``ApiEndpointNodeModel`` (provider side)
    and ``ApiCallNodeModel`` (consumer side) are abstract too, and each protocol adds one concrete
    class per role, which pins ``protocol`` with a default.

    An API node belongs to exactly one project, through ``EXPOSES_API`` or ``HAS_API_CALL``;
    ``project_id`` identifies the SQL project so cross-project queries can filter by workspace. Edges from
    UAST nodes only anchor the API in code and may be missing, e.g. for an endpoint read from an
    OpenAPI file.
    """

    __label__ = "Api"

    uid: str = StringProperty(required=True, unique_index=True)  # type: ignore[assignment]
    """UUIDv4 assigned after deduplication for each indexing pass."""

    project_id: int = IntegerProperty(required=True, index=True)  # type: ignore[assignment]
    """SQL project ID, shared by all versions of this API map."""

    protocol: str = StringProperty(required=True)  # type: ignore[assignment]
    """``rest``, ``grpc``, ``graphql``... Pinned by each concrete class, never passed by hand."""

    match_key: str | None = StringProperty(index=True)  # type: ignore[assignment]
    """Normalized operation hint for future matching, if known statically."""

    signature: str | None = StringProperty()  # type: ignore[assignment]
    """Human-readable form, e.g. ``GET /users/{id}`` or ``user.v1.UserService/GetUser``."""

    raw: str | None = StringProperty()  # type: ignore[assignment]
    """Text as written in the source, e.g. the route string or the URL expression."""

    source: str = StringProperty(default="code")  # type: ignore[assignment]
    """Where the API was found: ``code``, ``openapi``, ``proto`` or ``sdl``."""

    file_node_uid: str | None = StringProperty()  # type: ignore[assignment]
    """File where the endpoint is declared or the call is made."""

    metadata: dict | None = JSONProperty()  # type: ignore[assignment]
    """Protocol or framework specific extras that no query filters on."""

    def __init__(self, *args: Any, **kwargs: Any):
        if type(self) in (ApiNodeModel, ApiEndpointNodeModel, ApiCallNodeModel):
            raise TypeError(f"{type(self).__name__} is an abstract class")
        super().__init__(*args, **kwargs)


class ApiEndpointNodeModel(ApiNodeModel):
    """Provider side, abstract: an operation the project serves (route, RPC, resolver, subscriber)."""

    __label__ = "ApiEndpoint"

    framework: str | None = StringProperty()  # type: ignore[assignment]
    """e.g. ``fastapi``, ``express``, ``spring``."""

    project: RelationshipManager = RelationshipFrom("ProjectNodeModel", "EXPOSES_API")  # type: ignore[assignment]
    """Owning project, exactly one."""

    handlers: RelationshipManager = RelationshipFrom("UASTNodeModel", "HANDLES_API")  # type: ignore[assignment]
    """Innermost definitions that run the operation: methods or functions, not their class."""


class ApiCallNodeModel(ApiNodeModel):
    """Consumer side, abstract: one place in code that calls an operation (request, RPC, publish)."""

    __label__ = "ApiCall"

    library: str | None = StringProperty()  # type: ignore[assignment]
    """Client library, e.g. ``requests``, ``axios``, ``fetch``."""

    is_dynamic: bool = BooleanProperty(default=False)  # type: ignore[assignment]
    """The target is built at runtime and could only be partly resolved."""

    target_hint: str | None = StringProperty()  # type: ignore[assignment]
    """Host or base-URL expression, e.g. ``http://catalog:8000`` or ``${CATALOG_URL}``,
    which helps pick the target service."""

    project: RelationshipManager = RelationshipFrom("ProjectNodeModel", "HAS_API_CALL")  # type: ignore[assignment]
    """Owning project, exactly one."""

    call_site: RelationshipManager = RelationshipFrom("UASTNodeModel", "MAKES_API_CALL")  # type: ignore[assignment]
    """``Call`` node making the call; the enclosing function is reached through ``PARENT_OF``."""


class RestEndpointNodeModel(ApiEndpointNodeModel):
    """REST route served by the project."""

    __label__ = "RestEndpoint"

    protocol: str = StringProperty(default="rest")  # type: ignore[assignment]
    """Pinned: neomodel forbids ``required`` together with ``default``, so the base keeps
    ``required`` and every concrete class overrides it with its default."""

    http_method: str = StringProperty(required=True)  # type: ignore[assignment]
    """Upper case: ``GET``, ``POST`` or * for ALL"""

    path: str = StringProperty(required=True)  # type: ignore[assignment]
    """Full path template, router and mount prefixes included, e.g. ``/api/v1/users/{id}``."""

    path_params: list[str] = ArrayProperty(StringProperty())  # type: ignore[assignment]


class RestCallNodeModel(ApiCallNodeModel):
    """HTTP request made from code to a REST endpoint."""

    __label__ = "RestCall"

    protocol: str = StringProperty(default="rest")  # type: ignore[assignment]
    """Pinned, see ``RestEndpointNodeModel.protocol``."""

    http_method: str | None = StringProperty()  # type: ignore[assignment]
    """Upper case; ``None`` when it cannot be read statically."""

    path: str | None = StringProperty()  # type: ignore[assignment]
    """Path part of the URL, base URL removed; ``None`` when fully dynamic."""
