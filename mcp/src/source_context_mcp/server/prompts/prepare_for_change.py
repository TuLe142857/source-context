from typing import Annotated

from mcp.server import MCPServer
from pydantic import Field


def register_prompts(mcp: MCPServer) -> None:
    @mcp.prompt(
        description="Use when refactor code. Look for object(function, class, ...) usage to detect refactor effect"
    )
    def prepare_for_change(
        target: Annotated[
            str, Field(description="Name of the function, class, method, or variable you are about to change.")
        ],
        project: Annotated[str, Field(description="Project name where the target is located, if known.")] = "",
        change_description: Annotated[
            str, Field(description="Optional description of the change you intend to make.")
        ] = "",
    ) -> str:
        change_note = f"\nIntended change: {change_description}\n" if change_description else ""
        project_note = f" in project '{project}'" if project else ""

        return f"""
Prepare for a change to '{target}'{project_note}.{change_note}

Step 1: Locate the Target:
 - If the exact project, file, or node is unclear, use `list_workspaces` or \
 semantic search (`search_in_workspace` / `search_in_repository`) to find it.
 - Once the project is known, prefer `list_files_in_project` and `get_file_structure` to locate the node without \
 reading full file contents.
 - Use `get_node_info` to confirm you have the right node before proceeding.

Step 2: Understand the Current Implementation:
 - Call `get_node_content` on the target node to review its current signature and behavior.

Step 3: Assess the Blast Radius:
 - Call `get_callers` on the target node (with `workspace_id`) to get direct 1-level callers along with their \
 raw source code and `caller_count`.
 - Inspect each caller's `raw_code` to see whether the change propagates beyond that caller; if it does and \
 `caller_count > 0`, call `get_callers(workspace_id=..., node_id=caller.node_id)` to expand level 2.

Step 4: Check Internal Dependencies (if the change affects internal logic):
 - Call `get_callees` on the target node (with `workspace_id`) to inspect direct 1-level callees with their raw code, \
 or `get_call_hierarchy` for a multi-level overview of upstream and downstream flow.

Step 5: Summarize:
 - List every affected file/node found in Step 3.
 - Flag usages that are likely to break or need updating given the intended change.
 - Recommend what should be tested or reviewed before making the change."""
