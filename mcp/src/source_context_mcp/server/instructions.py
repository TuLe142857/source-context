SERVER_DESCRIPTION = (
    "SourceContextMCP gives AI coding assistants indexed access to codebase AST structures, "
    "call/reference graphs, API routes, and semantic vector search across workspaces and branches."
)

SERVER_INSTRUCTIONS = (
    "Use SourceContextMCP tools directly and avoid redundant file reads:\n"
    "1. Resolve scope once via `list_workspaces` if workspace_id/repository_id are unknown; reuse them afterward.\n"
    "2. Concept/behavior lookup: `search_in_repository` or `search_in_workspace` "
    "(returns deduplicated raw code directly; excludes tests by default).\n"
    "3. Direct 1-level impact/dependencies: `get_callers` (includes `api=...` routes and raw code for API handlers "
    "and callers with `caller_count > 0`; set `include_target_code=False` if target code is already known) and "
    "`get_callees` (returns callee raw code).\n"
    "4. Multi-level call chains: `get_call_hierarchy` (compact tree with file:line, `call=[...]`, `api=...`; "
    "excludes tests by default). Trust its output without re-calling `get_callers` on every hop.\n"
    "5. File outline/raw code: `get_file_structure` for compact symbol signatures and line ranges; `get_file_content` "
    "with `line_start`/`line_end` only when exact unreturned body lines are needed.\n"
    "6. Pass `include_tests=True` only when the user explicitly asks about test files.\n"
)
