"""Compact output formatters for MCP tools to minimize payload size and token overhead."""

import json
import re
from typing import Any

_BOILERPLATE_SUMMARY_RE = re.compile(
    r"^(?:Function|Method|Class)\s+`[^`]+`(?:\s+of class\s+`[^`]+`)?(?:\s+\([^)]*\))?\s+defined in\s+`[^`]+`\.?$"
)


def _clean_summary(summary: Any) -> str | None:
    """Strip noisy auto-generated boilerplate summaries while keeping real descriptions.

    Args:
        summary (Any): Raw summary string from graph metadata.

    Returns:
        str | None: Clean summary string, or None when empty or boilerplate.
    """
    if not isinstance(summary, str):
        return None
    text = summary.strip()
    if not text:
        return None
    if _BOILERPLATE_SUMMARY_RE.match(text):
        return None
    if text.startswith(("Function `", "Method `", "Class `")) and " defined in `" in text:
        return None
    return text


def to_compact_json(data: Any) -> str:
    """Serialize data to compact, single-line JSON without extra whitespace.

    Args:
        data (Any): Arbitrary JSON-serializable payload.

    Returns:
        str: Minified JSON string (or the original string if ``data`` is already a ``str``).
    """
    if isinstance(data, str):
        return data
    return json.dumps(data, separators=(",", ":"), ensure_ascii=False, default=str)


def _code_fence(code: str) -> str:
    """Return a markdown code fence that does not collide with backticks inside ``code``.

    Args:
        code (str): Raw source code text.

    Returns:
        str: A backtick fence string (at least ````` ``` `````).
    """
    fence = "```"
    while fence in code:
        fence += "`"
    return fence


def _format_loc(file_path: str | None, start_row: Any, end_row: Any) -> str:
    """Format a compact ``file_path:start-end`` location string.

    Args:
        file_path (str | None): Relative file path.
        start_row (Any): Starting 1-based line number, if available.
        end_row (Any): Ending 1-based line number, if available.

    Returns:
        str: Compact location string, or empty string if ``file_path`` is missing.
    """
    if not file_path:
        return ""
    if start_row is not None and end_row is not None and end_row != start_row:
        return f"{file_path}:{start_row}-{end_row}"
    if start_row is not None:
        return f"{file_path}:{start_row}"
    return file_path


def _append_code_block(lines: list[str], code: str) -> None:
    """Append a fenced code block to ``lines`` if ``code`` is non-empty.

    Args:
        lines (list[str]): Output line buffer to mutate.
        code (str): Source code snippet.
    """
    if not code:
        return
    fence = _code_fence(code)
    lines.append(fence)
    lines.append(code)
    lines.append(fence)


def _format_one_level_graph(
    data: Any,
    *,
    items_key: str,
    total_key: str,
    count_key: str,
    section_label: str,
) -> str:
    """Format a 1-level callers or callees payload as compact Markdown.

    Omits ``file_id`` and omits per-item ``repository_id`` whenever it matches
    ``target.repository_id``.

    Args:
        data (Any): Raw payload returned from the backend graph endpoint.
        items_key (str): Key containing the list of callers or callees.
        total_key (str): Key containing the total count.
        count_key (str): Per-item nested degree count key (``caller_count`` or ``callee_count``).
        section_label (str): Section header label (``Callers`` or ``Callees``).

    Returns:
        str: Compact Markdown representation, or minified JSON fallback if unexpected shape.
    """
    if not isinstance(data, dict) or not isinstance(data.get("target"), dict):
        return to_compact_json(data)

    target: dict[str, Any] = data["target"]
    target_repo_id = target.get("repository_id")
    workspace_id = data.get("workspace_id")

    target_name = target.get("name") or "<anonymous>"
    target_loc = _format_loc(target.get("file_path"), target.get("start_row"), target.get("end_row"))
    target_meta: list[str] = []
    target_api_endpoints = target.get("api_endpoints")
    if isinstance(target_api_endpoints, list) and target_api_endpoints:
        target_meta.append(f"api={', '.join(str(ep) for ep in target_api_endpoints)}")
    if workspace_id is not None:
        target_meta.append(f"workspace={workspace_id}")
    if target_repo_id is not None:
        target_meta.append(f"repo={target_repo_id}")
    if target.get("node_id"):
        target_meta.append(f"node_id={target['node_id']}")

    loc_part = f" ({target_loc})" if target_loc else ""
    meta_part = f" [{', '.join(target_meta)}]" if target_meta else ""

    lines: list[str] = [f"Target: {target_name}{loc_part}{meta_part}"]
    _append_code_block(lines, str(target.get("raw_code") or ""))

    raw_items = data.get(items_key)
    items: list[dict[str, Any]] = (
        [item for item in raw_items if isinstance(item, dict)] if isinstance(raw_items, list) else []
    )
    total = data.get(total_key, len(items))
    lines.append(f"{section_label} ({total}):")

    for idx, item in enumerate(items, 1):
        name = item.get("name") or "<anonymous>"
        loc = _format_loc(item.get("file_path"), item.get("start_row"), item.get("end_row"))
        meta: list[str] = []
        api_endpoints = item.get("api_endpoints")
        if isinstance(api_endpoints, list) and api_endpoints:
            meta.append(f"api={', '.join(str(ep) for ep in api_endpoints)}")
        call_lines = item.get("call_lines")
        if call_lines:
            meta.append(f"call={call_lines}")
        nested_count = int(item.get(count_key) or 0)
        if nested_count > 0:
            meta.append(f"{count_key}={nested_count}")
        item_repo_id = item.get("repository_id")
        if item_repo_id is not None and item_repo_id != target_repo_id:
            meta.append(f"repo={item_repo_id}")
        raw_code = str(item.get("raw_code") or "")
        if item.get("node_id") and (nested_count > 0 or not raw_code):
            meta.append(f"node_id={item['node_id']}")

        item_loc_part = f" ({loc})" if loc else ""
        item_meta_part = f" [{', '.join(meta)}]" if meta else ""
        summary = _clean_summary(item.get("summary"))
        summary_part = f" — {summary}" if (not raw_code and summary) else ""
        lines.append(f"{idx}. {name}{item_loc_part}{item_meta_part}{summary_part}")
        _append_code_block(lines, raw_code)

    _append_unlinked_calls(lines, data.get("unlinked_calls"), target_repo_id=target_repo_id)
    _append_module_importers(lines, data.get("module_importers"), target_repo_id=target_repo_id)

    return "\n".join(lines)


def _append_unlinked_calls(
    lines: list[str],
    unlinked_calls: Any,
    *,
    target_repo_id: Any,
) -> None:
    """Append compact AST unlinked call-site evidence when present."""
    if not isinstance(unlinked_calls, list) or not unlinked_calls:
        return
    lines.append("Unlinked call sites matching symbol names (no SCIP edge):")
    for group in unlinked_calls:
        if not isinstance(group, dict):
            continue
        sym = group.get("symbol") or "<unknown>"
        total_count = int(group.get("total_count") or 0)
        if group.get("omitted"):
            lines.append(f"- {sym}: {total_count} unlinked call sites (omitted; name is too common)")
            continue
        sites = group.get("sites")
        if not isinstance(sites, list) or not sites:
            continue
        lines.append(f"- {sym} ({total_count}):")
        for site in sites:
            if not isinstance(site, dict):
                continue
            loc = _format_loc(site.get("file_path"), site.get("line"), None)
            enclosing = site.get("enclosing_name")
            subject = site.get("subject")
            call_expr = f"{subject}.{sym}()" if subject else f"{sym}()"
            parts: list[str] = [loc] if loc else []
            if enclosing:
                parts.append(f"in {enclosing}")
            parts.append(f"`{call_expr}`")
            repo_id = site.get("repository_id")
            if repo_id is not None and repo_id != target_repo_id:
                parts.append(f"[repo={repo_id}]")
            lines.append(f"  - {' '.join(parts)}")


def _append_module_importers(
    lines: list[str],
    module_importers: Any,
    *,
    target_repo_id: Any,
) -> None:
    """Append compact file-level import trails for modules outside the call tree."""
    if not isinstance(module_importers, list) or not module_importers:
        return
    lines.append("Other files importing these modules (not in call tree):")
    for item in module_importers:
        if not isinstance(item, dict):
            continue
        fpath = item.get("file_path")
        if not fpath:
            continue
        imports = item.get("imports")
        imp_text = "; ".join(str(imp) for imp in imports) if isinstance(imports, list) and imports else ""
        repo_id = item.get("repository_id")
        repo_part = f" [repo={repo_id}]" if (repo_id is not None and repo_id != target_repo_id) else ""
        suffix = f" — {imp_text}" if imp_text else ""
        lines.append(f"- {fpath}{repo_part}{suffix}")


def format_callers_response(data: Any) -> str:
    """Format a ``get_callers`` response into compact Markdown.

    Args:
        data (Any): Response data from ``/graph/nodes/callers``.

    Returns:
        str: Compact Markdown output without redundant fields or JSON escaping.
    """
    return _format_one_level_graph(
        data,
        items_key="callers",
        total_key="total_callers",
        count_key="caller_count",
        section_label="Callers",
    )


def format_callees_response(data: Any) -> str:
    """Format a ``get_callees`` response into compact Markdown.

    Args:
        data (Any): Response data from ``/graph/nodes/callees``.

    Returns:
        str: Compact Markdown output without redundant fields or JSON escaping.
    """
    return _format_one_level_graph(
        data,
        items_key="callees",
        total_key="total_callees",
        count_key="callee_count",
        section_label="Callees",
    )


def _append_hierarchy_nodes(
    lines: list[str],
    nodes: list[Any],
    *,
    target_repo_id: Any,
    indent: int = 0,
) -> None:
    """Recursively render call hierarchy tree nodes as indented plain text.

    Args:
        lines (list[str]): Output line buffer.
        nodes (list[Any]): List of hierarchy node dictionaries.
        target_repo_id (Any): Target symbol's ``repository_id`` to elide redundant repo tags.
        indent (int, optional): Current indentation depth. Defaults to 0.
    """
    prefix = "  " * indent + "- "
    for node in nodes:
        if not isinstance(node, dict):
            continue
        name = node.get("name") or "<anonymous>"
        file_loc = node.get("file")
        meta: list[str] = []
        api_endpoints = node.get("api_endpoints")
        if isinstance(api_endpoints, list) and api_endpoints:
            meta.append(f"api={', '.join(str(ep) for ep in api_endpoints)}")
        call_lines = node.get("call_lines")
        if isinstance(call_lines, list) and call_lines:
            meta.append(f"call={call_lines}")
        node_repo_id = node.get("repository_id")
        if node_repo_id is not None and node_repo_id != target_repo_id:
            meta.append(f"repo={node_repo_id}")
        seen_above = bool(node.get("seen_above"))
        if seen_above:
            meta.append("seen_above")
        else:
            if node.get("has_more"):
                meta.append("has_more")
            if node.get("node_id"):
                meta.append(f"node_id={node['node_id']}")

        loc_part = f" ({file_loc})" if file_loc else ""
        meta_part = f" [{', '.join(meta)}]" if meta else ""
        raw_code = str(node.get("raw_code") or "") if not seen_above else ""
        summary = None if (seen_above or raw_code) else _clean_summary(node.get("summary"))
        summary_part = f" — {summary}" if summary else ""
        lines.append(f"{prefix}{name}{loc_part}{meta_part}{summary_part}")
        _append_code_block(lines, raw_code)

        children = node.get("children")
        if isinstance(children, list) and children:
            _append_hierarchy_nodes(lines, children, target_repo_id=target_repo_id, indent=indent + 1)


def format_call_hierarchy_response(data: Any) -> str:
    """Format a ``get_call_hierarchy`` response into a compact indented text tree.

    Args:
        data (Any): Response data from ``/graph/nodes/call-hierarchy``.

    Returns:
        str: Compact indented hierarchy tree, or minified JSON fallback if unexpected shape.
    """
    if not isinstance(data, dict) or not isinstance(data.get("target"), dict):
        return to_compact_json(data)

    target: dict[str, Any] = data["target"]
    target_repo_id = target.get("repository_id")
    workspace_id = data.get("workspace_id")
    depth = data.get("depth")

    target_name = target.get("name") or "<anonymous>"
    target_file = target.get("file")
    meta: list[str] = []
    target_api_endpoints = target.get("api_endpoints")
    if isinstance(target_api_endpoints, list) and target_api_endpoints:
        meta.append(f"api={', '.join(str(ep) for ep in target_api_endpoints)}")
    if workspace_id is not None:
        meta.append(f"workspace={workspace_id}")
    if target_repo_id is not None:
        meta.append(f"repo={target_repo_id}")
    if depth is not None:
        meta.append(f"depth={depth}")
    if target.get("node_id"):
        meta.append(f"node_id={target['node_id']}")

    loc_part = f" ({target_file})" if target_file else ""
    meta_part = f" [{', '.join(meta)}]" if meta else ""
    target_raw_code = str(target.get("raw_code") or "")
    summary = None if target_raw_code else _clean_summary(target.get("summary"))
    summary_part = f" — {summary}" if summary else ""
    lines: list[str] = [f"Target: {target_name}{loc_part}{meta_part}{summary_part}"]
    _append_code_block(lines, target_raw_code)

    for key, label in (("incoming", "Incoming callers"), ("outgoing", "Outgoing callees")):
        branch = data.get(key)
        if not isinstance(branch, dict):
            continue
        total_nodes = branch.get("total_nodes", 0)
        flags: list[str] = []
        if branch.get("truncated"):
            flags.append("truncated")
        if branch.get("depth_truncated"):
            flags.append("depth limit reached")
        flag_part = f" ({', '.join(flags)})" if flags else ""
        lines.append(f"{label} ({total_nodes}){flag_part}:")
        tree = branch.get("tree")
        if isinstance(tree, list) and tree:
            _append_hierarchy_nodes(lines, tree, target_repo_id=target_repo_id, indent=0)
        else:
            lines.append("  (none)")

    _append_unlinked_calls(lines, data.get("unlinked_calls"), target_repo_id=target_repo_id)
    _append_module_importers(lines, data.get("module_importers"), target_repo_id=target_repo_id)

    return "\n".join(lines)


def format_code_search_results(results: Any) -> str:
    """Format semantic code search results with raw source code into compact Markdown.

    Args:
        results (Any): List of result dicts containing ``raw_code`` and symbol metadata.

    Returns:
        str: Compact Markdown output, or minified JSON fallback if unexpected shape.
    """
    if not isinstance(results, list):
        return to_compact_json(results)
    if not results:
        return "No matching code snippets found."

    lines: list[str] = []
    for idx, item in enumerate(results, 1):
        if not isinstance(item, dict):
            lines.append(f"{idx}. {to_compact_json(item)}")
            continue
        name = item.get("name") or "<anonymous>"
        kind = item.get("kind")
        loc = _format_loc(item.get("file_path"), item.get("start_row"), item.get("end_row"))
        loc_bits = [bit for bit in (kind, loc) if bit]
        loc_part = f" ({', '.join(str(b) for b in loc_bits)})" if loc_bits else ""
        meta: list[str] = []
        if item.get("repository_id") is not None:
            meta.append(f"repo={item['repository_id']}")
        if item.get("score") is not None:
            meta.append(f"score={item['score']}")
        if item.get("node_id"):
            meta.append(f"node_id={item['node_id']}")
        meta_part = f" [{', '.join(meta)}]" if meta else ""
        lines.append(f"{idx}. {name}{loc_part}{meta_part}")
        code = str(item.get("raw_code") or item.get("code_snippet") or "")
        _append_code_block(lines, code)

    return "\n".join(lines)


def _append_structure_nodes(lines: list[str], nodes: list[Any], *, indent: int = 0) -> None:
    """Recursively render file structure nodes as a compact indented outline.

    Args:
        lines (list[str]): Output line buffer.
        nodes (list[Any]): List of file structure node dictionaries.
        indent (int, optional): Current indentation depth. Defaults to 0.
    """
    prefix = "  " * indent + "- "
    for node in nodes:
        if not isinstance(node, dict):
            continue
        node_type = node.get("type")
        type_part = f"[{node_type}] " if node_type else ""
        sig = node.get("signature") or node.get("name") or "<anonymous>"
        start_row = node.get("start_row")
        end_row = node.get("end_row")
        if start_row is not None and end_row is not None and end_row != start_row:
            loc_part = f" (L{start_row}-{end_row})"
        elif start_row is not None:
            loc_part = f" (L{start_row})"
        else:
            loc_part = ""
        node_id = node.get("id")
        id_part = f" [id={node_id}]" if node_id else ""
        lines.append(f"{prefix}{type_part}{sig}{loc_part}{id_part}")

        children = node.get("children")
        if isinstance(children, list) and children:
            _append_structure_nodes(lines, children, indent=indent + 1)


def format_file_structure(data: Any) -> str:
    """Format ``get_file_structure`` payloads as a compact indented outline.

    Args:
        data (Any): Response data from ``/graph/files/structure``.

    Returns:
        str: Compact outline text, or minified JSON fallback if unexpected shape.
    """
    if not isinstance(data, list):
        return to_compact_json(data)
    if not data:
        return "No matching files found."

    lines: list[str] = []
    for entry in data:
        if not isinstance(entry, dict):
            lines.append(to_compact_json(entry))
            continue
        file_path = entry.get("file_path") or "<unknown>"
        meta: list[str] = []
        if entry.get("file_id"):
            meta.append(f"file_id={entry['file_id']}")
        if entry.get("matched_by") and entry.get("matched_by") != "path_match":
            meta.append(f"matched_by={entry['matched_by']}")
        if entry.get("matched_symbol"):
            meta.append(f"matched_symbol={entry['matched_symbol']}")
        meta_part = f" [{', '.join(meta)}]" if meta else ""
        lines.append(f"File: {file_path}{meta_part}")

        structure = entry.get("structure")
        if isinstance(structure, list) and structure:
            _append_structure_nodes(lines, structure, indent=0)
        else:
            lines.append("  (no definitions)")

    return "\n".join(lines)
