# From source bytes to a unified syntax tree

[Architecture](architecture.md) · [Graph model](data-model.md#neo4j)

A Python function and a TypeScript function have different concrete syntax. Source Context
uses Tree-sitter to parse each file and a language adapter to translate selected constructs
into a **unified abstract syntax tree (UAST)**. Later stages can ask for a function, a call
or an import without knowing each grammar's node names.

## File selection and language resolution

The [parse stage](../backend/app/indexing/stages.py) resolves the configured project
directory inside the checkout. It walks entries in sorted order, skipping hidden names,
`node_modules`, `__pycache__`, `venv`, unsupported files and file symlinks that escape
the checkout. The size check reads at most the configured limit plus one byte. The template
sets `SOURCE_CONTEXT_SCANNER_MAX_FILE_SIZE_BYTES` to 1,000,000.

The [registry](../backend/app/engine/registry.py) chooses the grammar by filename.
The **project language** separately selects the SCIP indexer. For instance, a TypeScript
project can contain a JavaScript router and a TSX view. The parser can recognize both.

| Project language | File suffixes | Query |
| --- | --- | --- |
| Python | `.py`, `.pyi` | [Python](../backend/app/engine/languages/python/parser/query.scm) |
| JavaScript | `.js`, `.jsx`, `.mjs`, `.cjs` | [JavaScript](../backend/app/engine/languages/javascript/parser/query.scm) |
| TypeScript | `.ts`, `.mts`, `.cts` and a separate TSX grammar for `.tsx` | [TypeScript](../backend/app/engine/languages/typescript/parser/query.scm) |

Suffix matching ignores case. Duplicate registrations and ambiguous grammar matches raise
errors. Tree-sitter syntax errors generate a warning, but recovered nodes can still be indexed.

## How conversion works

```mermaid
flowchart LR
    Bytes[Source bytes] --> Tree[Concrete syntax tree]
    Tree --> Captures[Query captures by node ID]
    Captures --> Adapter[Adapter handlers]
    Adapter --> UAST[File UAST]
    Tree --> Sites[API syntax collection]
    UAST --> Sites
    Sites --> Save[Persist file and hierarchy]
```

A concrete syntax tree (CST) contains grammar-specific detail such as blocks and argument
lists. The [converter](../backend/app/engine/parser/uast/converter.py) runs the adapter's
query once, groups captures by Tree-sitter node ID and sorts them by adapter priority.
It starts a `container.file` builder with path and language, then walks the CST depth first.

| Capture family | Examples | Effect |
| --- | --- | --- |
| Definition | `@definition.function`, `@definition.class`, `@definition.parameter` | Construct a named declaration or binding. |
| Dependency | `@dependency.import`, `@dependency.export` | Record imported or exported names and aliases where supported. |
| Reference | `@reference.call`, `@reference.attribute`, `@reference.type` | Preserve a use site for later resolution. |
| Metadata | `@meta.doc`, `@meta.decorator`, `@meta.name` | Populate a builder or its scope with information about another construct. |

A handler can consume metadata, create a new child builder or let traversal continue
under the current parent. A new builder pushes a scope. After visiting its children, the
converter builds the node and attaches it to its parent. Uncaptured syntax can therefore
contain useful descendants without adding another graph level. An intervening unhandled
named node clears pending metadata so it does not drift into an unrelated declaration.

The [capture vocabulary](../backend/app/engine/parser/uast/types.py) is shared across
languages. Each adapter produces a subset. See the [node classes](../backend/app/engine/parser/uast/node.py)
for the fields available on each family.

```mermaid
classDiagram
    UASTNode <|-- ContainerNode
    UASTNode <|-- DefinitionNode
    UASTNode <|-- DependencyNode
    UASTNode <|-- ReferenceNode
    DefinitionNode <|-- TypeDefinitionNode
    DefinitionNode <|-- FunctionNode
    DefinitionNode <|-- VariableNode
    DependencyNode <|-- ImportNode
    DependencyNode <|-- ExportNode
    ReferenceNode <|-- CallNode
    ReferenceNode <|-- AttributeAccessNode
    ReferenceNode <|-- TypeReferenceNode
```

## Worked example

In the [sample checkout](../backend/tests/baseline/sample.py), `server/routes.py` contains

```python
@router.get("/users")
def users():
    return greeting("Tú")
```

The Python CST includes a decorated definition, a block, a return statement and a call.
The corresponding **excerpt** from the [recorded file tree](../backend/tests/baseline/fixtures/server.json)
is much smaller. Ranges below are zero-based byte offsets, with the end excluded.

```text
routes.py                           [0, 221)
├── Function greeting               [53, 111)
│   └── Variable name               [66, 75)
└── Function users                  [135, 174)
    └── Call greeting               [159, 174)
```

At this point the call has a name and location. The [SCIP pass](../backend/app/engine/graph/build.py) supplies
the identity of its target. The [API detector](../backend/app/engine/api_map/build.py) uses the decorator and the
router registration in `main.py` to identify the endpoint.

## Coordinates, signatures and storage

Tree-sitter records byte offsets and row/column positions. Apply byte offsets to the
original bytes before decoding. In `greeting("Tú")` the accented letter occupies two
UTF-8 bytes. A character slice on a decoded string can select the wrong text.

[Signature extraction](../backend/app/engine/parser/uast/signature.py) reconstructs compact
declarations from node fields. For example, the fixture contains `def users()`. Formatting
is shared across languages, so even a TypeScript function can have a Python-style signature.
Use the stored source range when exact syntax matters.

The [writer](../backend/app/engine/graph/save_node.py) persists one file and its ordered
hierarchy in a graph transaction. The pipeline retains a [StoredFile](../backend/app/engine/graph/files.py)
descriptor. Later stages read that file's nodes and source on demand. This bounds the
lifetime of the CST and UAST, though a single large file can still be expensive.

## Extending the registry

1. Declare the language and extensions in [source file metadata](../backend/app/domain/source_file.py).
2. Supply a grammar, query and adapter for each syntax variant. Use the existing
   [TypeScript registration](../backend/app/engine/languages/typescript/__init__.py) as a multi-grammar example.
3. Register the language in [the shared registry](../backend/app/engine/languages/__init__.py).
   Declare the sandbox and API detectors separately when available.
4. Cover filename selection, representative boundaries, malformed input and non-ASCII
   text. Check the [registry tests](../backend/tests/test_language_registry.py) and a
   [fixture replay](../backend/tests/baseline/replay.py) before relying on graph results.

Parsing a new language alone does not supply symbol resolution or framework knowledge.
