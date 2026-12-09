SERVER_DESCRIPTION = """
SourceContextMCP is an MCP server that gives AI coding assistants structured, queryable access to indexed source code \
across workspaces, repositories (one per tracked branch), and projects. It exposes tools to browse project/file \
structure, read file and code-node content, traverse call/reference graphs between code nodes, and run semantic \
(vector) search over a codebase — letting an agent explore and understand large, multi-repository codebases without \
needing direct local file access."
"""

SERVER_INSTRUCTIONS = (
    "SourceContextMCP provides intelligent, pre-indexed access to codebases, call graphs, AST structures, "
    "and AI vector semantic search.\n\n"
    "Core Guidelines:\n"
    "0. Resolve Scope First: at the start, call get_path_mapping(path=<absolute project root>) and use the "
    "returned workspace_id / repository_id directly. Call list_workspaces / list_repositories only for the values "
    "it returns as null. A repository_id identifies ONE tracked branch of a GitHub repository: if the local "
    "checkout (`git branch --show-current`) is on another branch than the mapped repository's branch_name, call "
    "list_repositories and use the repository whose git_url and branch_name match. "
    "Then call get_repository_overview before exploring.\n"
    "1. Semantic Search for Concepts: Use search_code_snippets (or search_in_repository) when asked to locate "
    "and explain functions/classes by what they DO; it returns actual implementation code snippets directly. "
    "Use search_symbols_metadata when you only need fast node IDs or file locations without loading code.\n"
    "2. File Outlines: Use get_file_structure(file='path/or/name') to inspect classes, functions, signatures, "
    "and docstrings of a specific file once the file name/path is known.\n"
    "3. Impact Analysis: Use analyze_impact(symbol='name') for one-shot impact analysis (callers, call lines, callees, "
    "affected files) to assess blast radius in a single call.\n"
    "4. Callers & Callees: Use find_node_usages(symbol='name') to find callers, and find_node_callees(symbol='name') "
    "to find internal functions/utilities called.\n"
    "5. Read Raw Source Code: Use get_file_content(file='path/or/name') only when you need "
    "the exact raw implementation body.\n"
    "6. Reuse Scope: once workspace_id and repository_id are known, pass them directly to every call; "
    "do not call listing tools again.\n"
    "7. Trust Graph & Vector Results: Use tool results directly. "
    "Do not repeatedly download raw file contents to manually grep.\n"
)
