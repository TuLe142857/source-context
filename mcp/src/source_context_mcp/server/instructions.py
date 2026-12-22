SERVER_DESCRIPTION = (
    "SourceContextMCP gives AI coding assistants indexed access to codebase AST structures, "
    "call/reference graphs, API routes, and semantic vector search across workspaces and branches."
)

SERVER_INSTRUCTIONS = (
    "Use SourceContextMCP tools directly and avoid redundant file reads:\n"
    "1. Resolve scope once via `list_resources` if multiple workspaces/repositories exist; when only one workspace "
    "is accessible, `workspace_id` can be omitted on `get_call_hierarchy`, `get_callers`, and `get_callees`.\n"
    "2. Concept/behavior lookup: `search_in_repository` or `search_in_workspace` "
    "(returns deduplicated raw code directly; excludes tests by default).\n"
    "3. Direct 1-level impact/dependencies: `get_callers` (includes `api=...` routes, raw code for API handlers "
    "and callers with `caller_count > 0`, and unlinked AST call sites when SCIP edges are missing; set "
    "`include_target_code=False` if target code is already known) and `get_callees` (returns callee raw code).\n"
    "4. Multi-level call chains: `get_call_hierarchy` (supports `depth` up to 10; compact tree with file:line, "
    "`call=[...]`, `api=...`, `has_more`, plus factual `Unlinked call sites` and `Other files importing these "
    "modules` for dynamic dispatch/imports; excludes tests by default). Prefer `include_code=False` with deeper "
    "`depth` (e.g. 8-10) for full impact analysis before reading individual files.\n"
    "5. File outline/raw code: `get_file_structure` for compact symbol signatures and line ranges; `get_file_content` "
    "with `line_start`/`line_end` only when exact unreturned body lines are needed.\n"
    "6. Pass `include_tests=True` only when the user explicitly asks about test files.\n"
)
