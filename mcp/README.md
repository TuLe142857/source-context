# Table of Contents
- [Introduction](#intro)
- [Requirements](#requirements)
- [Setup API Server](#setup-api-server)
- [Setup MCP Server](#setup-mcp-server)
- [Available CLI Commands](#available-cli-commands)
- [Available MCP Capabilities](#available-mcp-capabilities)
  - [Tools](#tools)
  - [Resources](#resources)
  - [Prompts](#prompts)

# Introduction <a name="intro"></a>
This MCP server runs on your local machine and communicates over the `stdio` (Standard Input/Output) transport - meaning
it talks to your coding agent through standard input/output streams rather than over the network.

The server is published to `PyPI`, so you can run it directly with the `uvx` command, without a
manual installation step.
- Package name: `source-context-mcp`
- For more details: https://pypi.org/project/source-context-mcp/

This MCP server does not analyze your source code by itself. It is a thin bridge:
 - It receives tool calls from your coding agent.
 - It forwards those calls, with your credentials, to a REST API server.
 - That API server is the one actually indexing and analyzing your codebase, and it returns the results back through
the MCP server to your agent.

So before using this MCP server, you need that REST API server up and running (locally or publicly hosted).

```mermaid
flowchart
    Agents["Coding Agents (Claude, Antigravity, ...)"]
    MCP["This MCP Server"]
    API["REST API Server (locally or publicly hosted)"]
    
    Agents --> MCP
    MCP --> API
```

# Requirements <a name="requirements"></a>
- uv: a Python package manager, used to run this MCP locally via the `uvx` command (similar in spirit to `npx` for
Node.js packages).
- Python version: 3.12+
- A running REST API server with authentication enabled — see [Setup API Server](#setup-api-server) below.

# Setup API Server <a name="setup-api-server"></a>
See: https://github.com/TuLe142857/source-context

This server manages your team workspace (a workspace can contain many repositories), handles indexing, analyzes the
codebase, and exposes the REST API that this MCP server calls. You can host it on your local machine or make it public
on the internet.

# Setup MCP Server <a name="setup-mcp-server"></a>
## Step 1: Get your Personal Access Token
Log in to your REST API server and generate a PAT (Personal Access Token) from your account settings. This token
authenticates the MCP server's requests to the API on your behalf - treat it like a password.

## Step 2: Configure the MCP Server
**Option A (recommended) — CLI commands:**
```shell
uvx source-context-mcp config set server-url http://localhost:8000/mcp/v1
uvx source-context-mcp config set token        # prompts for the token (hidden)
uvx source-context-mcp config show             # check the saved values (the token is masked)
```
`config set token <value>` also works, but saves the token in your shell history.

**Option B — edit the config file directly:**
Edit `~/.source_context_mcp/config.json` (Linux/macOS) or `C:\Users\{username}\.source_context_mcp\config.json`
(Windows). `uvx source-context-mcp config file` prints its path.
```json
{
  "server_url": "http://localhost:8000/mcp/v1",
  "token": "your token"
}
```

> **Upgrading from an older version:** the config file used to be `config.toml`. It is no longer read - move your
> settings into `config.json`, renamed to lowercase: `SERVER_URL` → `server_url`, `PAT` → `token`. The old
> `PATH_WORKSPACE` / `PATH_REPO` tables are replaced by `path_mappings` (below). The `config --server-url/--token`,
> `show-config` and `config-dir` commands are replaced by `config set`, `config show` and `config file`.

### Optional: map local directories to a workspace/repository <a name="path-mappings"></a>
Tell the agent which workspace and repository a folder on your machine belongs to, so it can resolve them with a
single `get_path_mapping(path)` call instead of `list_workspaces` → `list_repositories`. The branch is left to the
agent, which reads it from your local git checkout.

With the CLI (`PATH` defaults to the current directory):
```shell
uvx source-context-mcp map set --workspace-id 1 --repository-id 3   # options left out keep their value
uvx source-context-mcp map show                                     # what get_path_mapping returns for this directory
uvx source-context-mcp map list                                     # all mappings
uvx source-context-mcp map remove                                   # remove the mapping of this directory
```

Or edit the config file:
```json
{
  "server_url": "http://localhost:8000/mcp/v1",
  "token": "your token",
  "path_mappings": {
    "/home/me/Repos/my-repo": { "workspace_id": 1, "repository_id": 3 },
    "C:\\Users\\me\\Repos\\work": { "workspace_id": 2 }
  }
}
```

- Each key of `path_mappings` is a local directory path (host path).
- On Windows, every `\` in the path must be written as `\\` (JSON escaping). A single `\` either breaks the
  file (e.g. `\U`) or silently changes the path (e.g. `\n` becomes a newline).
- The path is compared exactly with the path the agent sends (no parent-directory matching, no path
  normalization), so use the project root path as your agent reports it. The `map` commands store the absolute path
  without a trailing slash and without resolving symlinks. If the same path appears twice, the last one wins.
- A field left out of an entry is returned as `null`; the agent then falls back to the listing tools for that value.

## Step 3: Add MCP server to your coding agent
This package is published to PyPI, so it can be run via `uvx source-context-mcp run`. It uses `typer` to wrap the MCP
server as a CLI (Command-Line Interface), so besides `run` it also exposes the `config` and `map` commands - see
[Available CLI Commands](#available-cli-commands) below.

### Antigravity (IDE & CLI)
Global scope - Edit `~/.gemini/config/mcp_config.json` (Linux/macOS) or
`C:\Users\{username}\.gemini\config\mcp_config.json` (Windows):
```json
{
    "mcpServers": {
        "source-context-mcp": {
            "command": "uvx",
            "args": ["source-context-mcp", "run"]
        }
    }
}
```

Project scope - Edit `.agents/mcp_config.json`:
```json
{
    "mcpServers": {
        "source-context-mcp": {
            "command": "uvx",
            "args": ["source-context-mcp", "run"]
        }
    }
}
```

### Claude Code
Global scope:
```shell
claude mcp add --scope user source-context-mcp -- uvx source-context-mcp run
```

Project scope - The following command writes to `.mcp.json`, which is shared with your team when committed to git:
```shell
claude mcp add --scope project source-context-mcp -- uvx source-context-mcp run
```

Local scope - Not shared with your team:
```shell
claude mcp add  source-context-mcp -- uvx source-context-mcp run
```

### Other Agents
If you're using a different coding agent, check its documentation for how to add a local MCP server over the `stdio`
transport. Most agents accept a generic JSON block like this:

```json
{
    "mcpServers": {
        "source-context-mcp": {
            "command": "uvx",
            "args": ["source-context-mcp", "run"]
        }
    }
}
```

# Available CLI Commands <a name="available-cli-commands"></a>
The package installs a `source-context-mcp` CLI (built with `typer`). Run `uvx source-context-mcp --help` at any time
to see this list from the tool itself.

| Command                                                          | Description                                                                                 |
|------------------------------------------------------------------|---------------------------------------------------------------------------------------------|
| `run [--server-url <url>] [--token <token>]`                     | Run the MCP server over `stdio`. The options override the saved config for this run only.   |
| `config set <key> [value]`                                       | Save a setting. `key`: `server-url` or `token`. Without `value`, prompts (hidden for token). |
| `config get <key>`                                               | Print a setting (the token is masked).                                                      |
| `config unset <key>`                                             | Reset a setting to its default.                                                             |
| `config show`                                                    | Print all settings as JSON (the token is masked).                                           |
| `config file`                                                    | Print the path of the config file.                                                          |
| `map set [PATH] [--workspace-id <id>] [--repository-id <id>]`    | Map a directory to a workspace/repository. Options left out keep their value.               |
| `map show [PATH]`                                                | Print the mapping of a directory, as `get_path_mapping` sees it.                            |
| `map list`                                                       | Print all mappings.                                                                         |
| `map remove [PATH]`                                              | Remove the mapping of a directory.                                                          |

`PATH` defaults to the current directory.

Global option (on the base `source-context-mcp` command):
- `--version` - print the installed package version and exit.

# Available MCP Capabilities <a name="available-mcp-capabilities"></a>

## Tools <a name="tools"></a>
Tools are like functions that this MCP server exposes to your coding agent. This server provides the following tools:

### General
- `get_path_mapping(path)` - Get the `workspace_id` and `repository_id` a local directory is mapped to (see
[path mappings](#path-mappings)). Agents call it first to skip the listing tools below.
- `list_workspaces()` - List all workspaces accessible to the current user.
- `list_repositories(workspace_id)` - List all repositories in a workspace.
- `list_branches(workspace_id, repository_id)` - List all branches in a repository.
- `list_projects(workspace_id, repository_id, branch_name)` - List all projects on a branch.
- `get_repository_overview(repository_id, workspace_id?, include_readme?)` - One-call overview of a repository:
summary, languages, frameworks, sub-projects, entrypoints and directory map.

### Graph (code structure & relationships)
Tools marked with `file` / `symbol` accept a file path/name or a symbol name instead of an ID; pass
`repository_id` (and optionally `workspace_id`) to narrow the lookup.
- `list_files_in_project(project_id)` - List all files in a project.
- `get_file_structure(file? | file_id?, repository_id?, workspace_id?)` - Outline of a file: classes, functions,
signatures, line ranges, docstrings.
- `get_file_content(file? | file_id?, line_start?, line_end?, repository_id?, workspace_id?)` - Raw source of a file,
or a line range of it.
- `get_node_info(node_id)` - Get node metadata: id, name, file_id, position in file.
- `get_node_content(node_id)` - Get a node's source content.
- `find_node_usages(symbol? | node_id?, file?, repository_id?, workspace_id?)` - Callers and references of a symbol,
with file paths and call-site lines.
- `find_node_callees(symbol? | node_id?, file?, repository_id?, workspace_id?)` - What a symbol calls, with file paths
and call-site lines.
- `analyze_impact(symbol? | node_id?, file?, repository_id?, workspace_id?)` - Blast radius of changing a symbol in one
call: definition, callers, callees and affected files.
- `find_unused_nodes_in_project(project_id)` - Functions, methods and classes not referenced anywhere in a project.
- `find_unused_nodes_in_file(file_id)` - Top-level symbols of a file with no incoming references (tests excluded).

### Vector (semantic search)
- `search_code_snippets(query, repository_id, branch_name?, top_k?)` - Semantic search in a repository branch,
returning the matching code snippets.
- `search_symbols_metadata(query, repository_id, branch_name?, top_k?)` - Same search, returning only `node_id`, name
and file path (no code) - lighter, for feeding other tools.
- `search_in_repo_and_branch(query, repository_id, branch_name?, top_k?)` - Alias of `search_code_snippets`.
- `search_in_workspace(query, workspace_id, top_k?)` - Semantic search across all repositories and branches in a
workspace.

`branch_name` defaults to `master` when omitted.

### API map (endpoints & calls between services)
- `list_api_endpoints_in_project(project_id)` - List API endpoints (e.g. REST routes) served by a project, with their handler node and number of callers.
- `list_api_calls_in_project(project_id)` - List outgoing API calls made by a project, with the endpoints they resolve to (possibly in other projects).

> Note: development builds (versions containing `dev`) also register an internal `debug` tool for inspecting the
> server's configuration. It is not available in stable releases.

## Resources <a name="resources"></a>
Not implemented yet.

## Prompts <a name="prompts"></a>
Prompts are reusable, pre-written instructions your coding agent can pull in as a starting point for a task. This
server provides the following prompts:

- `analyze_architecture(project)` - Analyze the software architecture of the given project: locate it, inspect its
file/project structure, and trace dependencies to produce a structured architecture summary.
- `prepare_for_change(target, project?, change_description?)` - Use before refactoring: look up usages of a
function, class, or other object and assess the blast radius of a change. *(work in progress)*
- `summarize_file(file, project?)` - Summarize a file. *(work in progress)*
