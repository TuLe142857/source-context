from concurrent.futures import ThreadPoolExecutor
import json
import logging
from typing import Any, cast

from botocore.exceptions import BotoCoreError, ClientError
from mypy_boto3_s3 import S3Client
from neomodel import db

from app.core import AppException, ErrorCode
from app.core.config import settings
from app.infra.s3 import get_s3_client

from .model import (
    ApiCallNodeModel,
    ApiEndpointNodeModel,
    ApiNodeModel,
    FileNodeModel,
    FunctionNodeModel,
    ProjectNodeModel,
    TypeDefinitionNodeModel,
    UASTNodeModel,
)

logger = logging.getLogger(__name__)

_UNUSED_NODES_CONDITION = """
WHERE d.kind IN ["function", "method", "class"]
  AND NOT EXISTS {
    MATCH (d)-[:PARENT_OF*0..]->()<-[:REFERENCE_TO]-(r)
    WHERE NOT (
        r.file_node_uid = d.file_node_uid
        AND r.start_byte >= d.start_byte
        AND r.end_byte <= d.end_byte
    )
  }
RETURN d
ORDER BY d.file_node_uid, d.start_byte
"""
"""Only functions, methods and classes are checked: the call graph does not record plain
reads of a name (``return x``), so variables, parameters and constants would always look
unused. A node is unused when neither it nor any of its children is referenced from
outside its own span - recursion does not count, a used method keeps its class alive."""

_UNUSED_NODES_IN_PROJECT_QUERY = (
    """
MATCH (:Project {uid: $project_id})-[:INCLUDES]->(:File)
      -[:DECLARE]->()-[:PARENT_OF*0..]->(d:Definition)
"""
    + _UNUSED_NODES_CONDITION
)

_UNUSED_NODES_IN_FILE_QUERY = (
    """
MATCH (:File {uid: $file_id})-[:DECLARE]->()-[:PARENT_OF*0..]->(d:Definition)
"""
    + _UNUSED_NODES_CONDITION
)

_API_ENDPOINTS_IN_PROJECT_QUERY = """
MATCH (:Project {uid: $project_id})-[:EXPOSES_API]->(e:ApiEndpoint)
OPTIONAL MATCH (h:Node)-[:HANDLES_API]->(e)
OPTIONAL MATCH (f:File {uid: e.file_node_uid})
OPTIONAL MATCH (c:ApiCall)-[:RESOLVES_TO]->(e)
WITH e, h, f, count(DISTINCT c) AS caller_count
RETURN e, h.uid, h.start_row, f.relative_path, caller_count
"""
"""Endpoints of a project (API nodes written by app/engine/api_map), with their handler
node, file path and the number of calls resolved to them."""

_API_CALLS_IN_PROJECT_QUERY = """
MATCH (:Project {uid: $project_id})-[:HAS_API_CALL]->(c:ApiCall)
OPTIONAL MATCH (n:Node)-[:MAKES_API_CALL]->(c)
OPTIONAL MATCH (f:File {uid: c.file_node_uid})
OPTIONAL MATCH (c)-[r:RESOLVES_TO]->(e:ApiEndpoint)
WITH c, n, f, collect(
    CASE WHEN e IS NULL THEN NULL ELSE {
        endpoint_id: e.uid, project_id: e.project_id, signature: e.signature,
        rule: r.rule, confidence: r.confidence
    } END
) AS targets
RETURN c, n.uid, n.start_row, f.relative_path, targets
"""
"""API calls of a project, with their call node, file path and the endpoints they resolve to."""


class GraphService:
    def __init__(self, s3_client: S3Client):
        self.s3_client = s3_client

    def get_uast_node(self, node_id: str) -> UASTNodeModel:
        """
        Raises:
            AppException:
                ErrorCode.RESOURCE_NOT_FOUND
        """
        node = UASTNodeModel.nodes.get_or_none(uid=node_id)
        if node is None:
            raise AppException(ErrorCode.RESOURCE_NOT_FOUND)
        return cast(UASTNodeModel, node)

    def get_project_node(self, project_id: int) -> ProjectNodeModel:
        """
        Raises:
            AppException:
                ErrorCode.RESOURCE_NOT_FOUND
        """
        project_node: ProjectNodeModel | None = ProjectNodeModel.nodes.get_or_none(
            uid=project_id
        )
        if project_node is None:
            raise AppException(ErrorCode.RESOURCE_NOT_FOUND)
        return project_node

    def get_file_node(self, file_id: str) -> FileNodeModel:
        """
        Raises:
            AppException:
                ErrorCode.RESOURCE_NOT_FOUND
        """
        file_node: FileNodeModel | None = FileNodeModel.nodes.get_or_none(uid=file_id)
        if file_node is None:
            raise AppException(ErrorCode.RESOURCE_NOT_FOUND)
        return file_node

    def get_file_project_id(self, file_id: str) -> int | None:
        """Resolve the owning Project UID for a File node.

        Args:
            file_id (str): File node UID.

        Returns:
            int | None: Owning project UID, or None if unlinked.
        """
        rows, _ = db.cypher_query(
            """
            MATCH (p:Project)-[:INCLUDES]->(f:File {uid: $file_id})
            RETURN p.uid
            LIMIT 1
            """,
            {"file_id": file_id},
        )
        if not rows or rows[0][0] is None:
            return None
        return int(rows[0][0])

    def get_node_project_id(self, node_uid: str) -> int | None:
        """Resolve the owning Project UID for a UAST Node.

        Args:
            node_uid (str): UAST node UID.

        Returns:
            int | None: Owning project UID, or None if unlinked.
        """
        rows, _ = db.cypher_query(
            """
            MATCH (n:Node {uid: $node_uid})
            MATCH (p:Project)-[:INCLUDES]->(f:File {uid: n.file_node_uid})
            RETURN p.uid
            LIMIT 1
            """,
            {"node_uid": node_uid},
        )
        if not rows or rows[0][0] is None:
            return None
        return int(rows[0][0])

    def list_files_in_projects(
        self,
        project_id: int,
        include_tests: bool = False,
        path_prefix: str | None = None,
    ) -> list[tuple[str, str]]:
        """List files belonging to a project, sorted by relative path.

        Args:
            project_id (int): Project node UID.
            include_tests (bool, optional): Include test files when True. Defaults to False.
            path_prefix (str | None, optional): Optional prefix or substring filter on
                ``relative_path``. Defaults to None.

        Returns:
            list[tuple[str, str]]: Sorted list of ``(relative_path, file_uid)`` pairs.

        Raises:
            AppException:
                With ErrorCode.RESOURCE_NOT_FOUND - project not found.
        """
        project_node = self.get_project_node(project_id)
        file_nodes: list[FileNodeModel] = project_node.files.all()
        clean_prefix = path_prefix.strip().lstrip("/").lower() if path_prefix else ""
        results: list[tuple[str, str]] = []
        for f in file_nodes:
            if f.relative_path is None:
                continue
            if not include_tests and self._is_test_path(f.relative_path):
                continue
            if clean_prefix and clean_prefix not in f.relative_path.lower():
                continue
            results.append((f.relative_path, f.uid))
        results.sort(key=lambda item: item[0])
        return results

    def find_files_by_path(
        self,
        query: str,
        project_ids: list[int] | None = None,
        limit: int = 5,
    ) -> list[FileNodeModel]:
        """Find FileNodeModels matching a path or name query.

        Args:
            query (str): File name, relative path, or partial path query.
            project_ids (list[int] | None, optional): Optional list of project UIDs to filter within. Defaults to None.
            limit (int, optional): Maximum number of files to return. Defaults to 5.

        Returns:
            list[FileNodeModel]: List of matched FileNodeModel instances.
        """
        clean_query = query.strip().lstrip("/")
        if not clean_query:
            return []

        if project_ids is not None and len(project_ids) == 0:
            return []

        has_project_filter = project_ids is not None
        params: dict[str, Any] = {
            "query": clean_query,
            "has_project_filter": has_project_filter,
            "project_ids": project_ids or [],
            "limit": limit,
        }

        # Step 1: Exact, Suffix, or Filename match (ordered by match specificity)
        cypher = """
        MATCH (p:Project)-[:INCLUDES]->(f:File)
        WHERE ($has_project_filter = false OR p.uid IN $project_ids)
          AND (
            f.uid = $query
            OR f.relative_path = $query
            OR f.name = $query
            OR f.relative_path ENDS WITH ('/' + $query)
            OR $query ENDS WITH ('/' + f.relative_path)
            OR toLower(f.name) = toLower($query)
            OR toLower(f.relative_path) ENDS WITH toLower($query)
          )
        RETURN f
        ORDER BY
          CASE
            WHEN f.uid = $query THEN 0
            WHEN f.relative_path = $query THEN 1
            WHEN f.relative_path ENDS WITH ('/' + $query) THEN 2
            WHEN $query ENDS WITH ('/' + f.relative_path) THEN 3
            WHEN f.name = $query THEN 4
            WHEN toLower(f.relative_path) = toLower($query) THEN 5
            WHEN toLower(f.relative_path) ENDS WITH ('/' + toLower($query)) THEN 6
            WHEN toLower(f.name) = toLower($query) THEN 7
            ELSE 8
          END ASC,
          size(coalesce(f.relative_path, '')) ASC,
          f.relative_path ASC
        LIMIT $limit
        """
        rows, _ = db.cypher_query(cypher, params, resolve_objects=True)
        file_nodes: list[FileNodeModel] = [
            row[0] for row in rows if isinstance(row[0], FileNodeModel)
        ]

        # Step 2: Fallback substring match if no exact/suffix match found
        if not file_nodes:
            fallback_cypher = """
            MATCH (p:Project)-[:INCLUDES]->(f:File)
            WHERE ($has_project_filter = false OR p.uid IN $project_ids)
              AND (
                toLower(f.name) CONTAINS toLower($query)
                OR toLower(f.relative_path) CONTAINS toLower($query)
              )
            RETURN f
            ORDER BY
              size(coalesce(f.relative_path, '')) ASC,
              f.relative_path ASC
            LIMIT $limit
            """
            fb_rows, _ = db.cypher_query(fallback_cypher, params, resolve_objects=True)
            file_nodes = [
                row[0] for row in fb_rows if isinstance(row[0], FileNodeModel)
            ]

        return file_nodes

    def get_file_structure(self, file_id: str) -> list[dict[str, Any]]:
        """Retrieves compact hierarchical file structure (classes, methods, and functions).

        Args:
            file_id (str): FileNodeModel's uid.

        Returns:
            list[dict[str, Any]]: Hierarchical list of definitions ordered by ``start_row``
                with ``id``, ``type``, ``signature``, ``start_row``, ``end_row``, and
                optional nested ``children``.

        Raises:
            AppException: ErrorCode.RESOURCE_NOT_FOUND if file is not found.
        """
        file_node = self.get_file_node(file_id)

        def _build_node_dict(
            n: TypeDefinitionNodeModel | FunctionNodeModel,
        ) -> dict[str, Any]:
            children_res: list[dict[str, Any]] = []
            for c in n.children.all():
                if isinstance(c, (TypeDefinitionNodeModel, FunctionNodeModel)):
                    children_res.append(_build_node_dict(c))
            children_res.sort(key=lambda item: item.get("start_row") or 0)

            node_dict: dict[str, Any] = {
                "id": n.uid,
                "type": getattr(n, "kind", n.node_type),
                "signature": getattr(n, "signature", None) or n.name,
                "start_row": _line(n.start_row),
                "end_row": _line(n.end_row),
            }
            if children_res:
                node_dict["children"] = children_res
            return node_dict

        nodes: list[UASTNodeModel] = file_node.children.all()
        result: list[dict[str, Any]] = []
        for node in nodes:
            if isinstance(node, (TypeDefinitionNodeModel, FunctionNodeModel)):
                result.append(_build_node_dict(node))

        result.sort(key=lambda item: item.get("start_row") or 0)
        return result

    def get_file_content(self, file_node_id: str) -> bytes | None:
        """
        Returns:
            None if file_source_code key is not stored on file node.
        Raises:
            AppException:
                ErrorCode.RESOURCE_NOT_FOUND

        """
        file_node = self.get_file_node(file_node_id)

        if (file_node.source_code_key is None) or (len(file_node.source_code_key) == 0):
            return None

        s3_client = get_s3_client()
        response = s3_client.get_object(
            Bucket=settings.s3.bucket, Key=file_node.source_code_key
        )
        return response["Body"].read()

    def get_node_content(self, node_uid: str) -> str | None:
        """
        Get the source code of an `UASTNodeModel`
        Args:
            node_uid: uid of the `UASTNodeModel`
        Returns:
        """
        node = self.get_uast_node(node_uid)

        source_bytes = self.get_file_content(node.file_node_uid)
        if source_bytes is None:
            return None
        return self._slice_source_code(source_bytes, node.start_byte, node.end_byte)

    def get_nodes_source_metadata(
        self, node_ids: list[str]
    ) -> dict[str, dict[str, Any]]:
        """Batch-fetch file location, byte spans, and S3 keys for candidate node UIDs.

        Args:
            node_ids (list[str]): Candidate UAST node UIDs.

        Returns:
            dict[str, dict[str, Any]]: Mapping from node UID to metadata dictionary
                containing ``node_id``, ``file_id``, ``start_byte``, ``end_byte``,
                ``start_row``, ``end_row``, ``file_path``, and ``source_code_key``.
        """
        if not node_ids:
            return {}
        cypher = """
        UNWIND $node_ids AS uid
        MATCH (n:Node {uid: uid})
        OPTIONAL MATCH (f:File {uid: n.file_node_uid})
        RETURN
            n.uid AS node_id,
            n.file_node_uid AS file_id,
            n.start_byte AS start_byte,
            n.end_byte AS end_byte,
            n.start_row AS start_row,
            n.end_row AS end_row,
            f.relative_path AS file_path,
            f.source_code_key AS source_code_key
        """
        rows, cols = db.cypher_query(cypher, {"node_ids": node_ids})
        meta_by_id: dict[str, dict[str, Any]] = {}
        for row in rows:
            record = dict(zip(cols, row))
            nid = record.get("node_id")
            if nid:
                record["start_row"] = _line(record.get("start_row"))
                record["end_row"] = _line(record.get("end_row"))
                meta_by_id[str(nid)] = record
        return meta_by_id

    def read_nodes_raw_code(self, nodes_meta: list[dict[str, Any]]) -> dict[str, str]:
        """Batch-fetch and slice raw source code from S3 for selected node metadata records.

        Args:
            nodes_meta (list[dict[str, Any]]): Metadata dicts returned by
                ``get_nodes_source_metadata``.

        Returns:
            dict[str, str]: Mapping from node UID to decoded raw source code.
        """
        s3_keys: set[str] = {
            key
            for meta in nodes_meta
            if isinstance((key := meta.get("source_code_key")), str) and key
        }
        file_blobs = self._read_s3_files(s3_keys)
        result: dict[str, str] = {}
        for meta in nodes_meta:
            nid = meta.get("node_id")
            if not nid:
                continue
            source_key = meta.get("source_code_key")
            source_bytes = (
                file_blobs.get(source_key) if isinstance(source_key, str) else None
            )
            result[str(nid)] = self._slice_source_code(
                source_bytes,
                meta.get("start_byte"),
                meta.get("end_byte"),
            )
        return result

    def find_usage(self, node_id: str) -> list[dict] | None:
        """
        Find nodes that reference to this node
        Args:
            node_id: this node's uid

        Returns:
            - ``list[node_id]`` of nodes that reference to this node.
            - ``None`` if node_uid is not found.
        """
        node = self.get_uast_node(node_id)
        refs_by: list[UASTNodeModel] = node.referenced_by.all()
        return [
            {
                "id": r.uid,
                "name": r.name,
                "file_id": r.file_node_uid,
                "node_type": r.node_type,
                "kind": getattr(r, "kind", None),
            }
            for r in refs_by
        ]

    def find_callees(self, node_uid: str) -> list[dict] | None:
        """
        Find nodes that this node or its children reference to.

        Args:
            node_uid:
        Returns:
            - ``list[node_id]`` of nodes that this node or its children reference to
            - ``None`` if node_uid is not found.
        """

        node = self.get_uast_node(node_uid)

        callees: list[dict] = []

        for r in cast(list[UASTNodeModel], node.references.all()):
            callees.append(
                {
                    "id": r.uid,
                    "name": r.name,
                    "file_id": r.file_node_uid,
                    "node_type": r.node_type,
                    "kind": getattr(r, "kind", None),
                }
            )

        for child in cast(list[UASTNodeModel], node.children.all()):
            child_callees = self.find_callees(child.uid)
            if child_callees is not None:
                callees += child_callees

        return callees

    def find_symbol_definitions(
        self,
        symbol: str,
        file_query: str | None = None,
        project_ids: list[int] | None = None,
        limit: int = 5,
    ) -> list[tuple[UASTNodeModel, FileNodeModel]]:
        """Find definition nodes and their parent files matching a symbol name.

        Args:
            symbol (str): Symbol name (function, class, method).
            file_query (str | None, optional): Optional file name or path filter. Defaults to None.
            project_ids (list[int] | None, optional): Optional project IDs filter. Defaults to None.
            limit (int, optional): Maximum definitions to return. Defaults to 5.

        Returns:
            list[tuple[UASTNodeModel, FileNodeModel]]: List of (definition_node, file_node) tuples.
        """
        clean_symbol = symbol.strip()
        if not clean_symbol:
            return []

        if project_ids is not None and len(project_ids) == 0:
            return []

        has_project_filter = project_ids is not None
        clean_file = file_query.strip().lstrip("/") if file_query else ""
        has_file_filter = bool(clean_file)

        parent_symbol = ""
        member_symbol = ""
        has_parent_symbol = False
        if "::" in clean_symbol:
            parent_part, member_part = clean_symbol.rsplit("::", 1)
            if parent_part and member_part:
                parent_symbol = parent_part.rsplit("::", 1)[-1].strip()
                member_symbol = member_part.strip()
                has_parent_symbol = bool(parent_symbol and member_symbol)
        elif "." in clean_symbol:
            parent_part, member_part = clean_symbol.rsplit(".", 1)
            if parent_part and member_part:
                parent_symbol = parent_part.rsplit(".", 1)[-1].strip()
                member_symbol = member_part.strip()
                has_parent_symbol = bool(parent_symbol and member_symbol)

        params: dict[str, Any] = {
            "symbol": clean_symbol,
            "parent_symbol": parent_symbol,
            "member_symbol": member_symbol,
            "has_parent_symbol": has_parent_symbol,
            "has_project_filter": has_project_filter,
            "project_ids": project_ids or [],
            "has_file_filter": has_file_filter,
            "file_query": clean_file,
            "limit": limit,
        }

        cypher = """
        MATCH (p:Project)-[:INCLUDES]->(f:File)-[:DECLARE]->()-[:PARENT_OF*0..]->(d:Definition)
        WHERE ($has_project_filter = false OR p.uid IN $project_ids)
          AND (
            $has_file_filter = false
            OR f.relative_path = $file_query
            OR f.relative_path ENDS WITH ('/' + $file_query)
            OR $file_query ENDS WITH ('/' + f.relative_path)
            OR f.name = $file_query
          )
          AND (
            d.name = $symbol
            OR toLower(d.name) = toLower($symbol)
            OR (
              $has_parent_symbol = true
              AND (d.name = $member_symbol OR toLower(d.name) = toLower($member_symbol))
              AND EXISTS {
                MATCH (parent:Definition)-[:PARENT_OF]->(d)
                WHERE parent.name = $parent_symbol OR toLower(parent.name) = toLower($parent_symbol)
              }
            )
          )
        RETURN d, f
        ORDER BY
          CASE
            WHEN $has_parent_symbol = true
              AND d.name = $member_symbol
              AND EXISTS {
                MATCH (parent:Definition)-[:PARENT_OF]->(d)
                WHERE parent.name = $parent_symbol
              } THEN 0
            WHEN d.name = $symbol THEN 0
            WHEN $has_parent_symbol = true
              AND toLower(d.name) = toLower($member_symbol)
              AND EXISTS {
                MATCH (parent:Definition)-[:PARENT_OF]->(d)
                WHERE toLower(parent.name) = toLower($parent_symbol)
              } THEN 1
            ELSE 2
          END ASC,
          CASE
            WHEN $has_file_filter = false THEN 0
            WHEN f.relative_path = $file_query THEN 0
            WHEN f.relative_path ENDS WITH ('/' + $file_query) THEN 1
            WHEN $file_query ENDS WITH ('/' + f.relative_path) THEN 2
            ELSE 3
          END ASC,
          size(coalesce(f.relative_path, '')) ASC,
          f.relative_path ASC,
          coalesce(d.start_row, 0) ASC
        LIMIT $limit
        """
        rows, _ = db.cypher_query(cypher, params, resolve_objects=True)
        results: list[tuple[UASTNodeModel, FileNodeModel]] = []
        for row in rows:
            if (
                len(row) >= 2
                and isinstance(row[0], UASTNodeModel)
                and isinstance(row[1], FileNodeModel)
            ):
                results.append((row[0], row[1]))

        if not results and has_parent_symbol and member_symbol:
            return self.find_symbol_definitions(
                symbol=member_symbol,
                file_query=file_query,
                project_ids=project_ids,
                limit=limit,
            )

        return results

    def _read_s3_files(self, source_code_keys: set[str]) -> dict[str, bytes]:
        """Fetch multiple source files from S3 concurrently, deduplicated by key.

        Args:
            source_code_keys (set[str]): Unique S3 object keys to download.

        Returns:
            dict[str, bytes]: Mapping from S3 key to raw file bytes for keys
                that were fetched successfully.
        """
        valid_keys = [key for key in source_code_keys if key]
        if not valid_keys:
            return {}

        s3_client = get_s3_client()
        bucket = settings.s3.bucket

        def _fetch_one(key: str) -> tuple[str, bytes | None]:
            try:
                response = s3_client.get_object(Bucket=bucket, Key=key)
                return key, response["Body"].read()
            except (ClientError, BotoCoreError, OSError) as exc:
                logger.warning(
                    "Failed to fetch source code key '%s' from S3: %s", key, exc
                )
                return key, None

        if len(valid_keys) == 1:
            key, data = _fetch_one(valid_keys[0])
            return {key: data} if data is not None else {}

        max_workers = min(8, len(valid_keys))
        results: dict[str, bytes] = {}
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            for key, data in executor.map(_fetch_one, valid_keys):
                if data is not None:
                    results[key] = data
        return results

    @staticmethod
    def _expand_start_byte_for_decorators(source_bytes: bytes, start_byte: int) -> int:
        """Expand ``start_byte`` upward to include contiguous ``@decorator`` blocks.

        Supports single-line, multi-line, and stacked decorators for Python and
        TypeScript/JavaScript without requiring re-indexing.

        Args:
            source_bytes (bytes): Full file bytes.
            start_byte (int): Original node start byte offset.

        Returns:
            int: Adjusted start byte including leading decorators, or ``start_byte``
                unchanged when no leading decorator block is present.
        """
        if start_byte <= 0 or start_byte > len(source_bytes):
            return start_byte

        line_start = source_bytes.rfind(b"\n", 0, start_byte) + 1
        leading = source_bytes[line_start:start_byte]
        if leading.strip(b" \t"):
            return start_byte
        def_indent = len(leading)

        prefix_lines = source_bytes[:line_start].splitlines(keepends=True)
        if not prefix_lines:
            return start_byte

        boundary_prefixes = (
            "def ",
            "async def ",
            "class ",
            "return ",
            "return",
            "if ",
            "for ",
            "while ",
            "function ",
            "export ",
            "import ",
            "from ",
        )

        best_start = start_byte
        cur_offset = line_start
        in_candidate = False
        scanned = 0
        max_scan_lines = 80

        for raw_line in reversed(prefix_lines):
            cur_offset -= len(raw_line)
            scanned += 1
            if scanned > max_scan_lines:
                break

            line_text = raw_line.decode("utf-8", errors="replace")
            stripped = line_text.strip()
            indent = len(line_text) - len(line_text.lstrip(" \t"))

            if not in_candidate:
                if not stripped:
                    break
                if stripped.startswith("@") and indent == def_indent:
                    best_start = cur_offset + indent
                    continue
                if stripped.endswith(")") and indent >= def_indent:
                    in_candidate = True
                    continue
                break
            else:
                if stripped.startswith("@") and indent == def_indent:
                    best_start = cur_offset + indent
                    in_candidate = False
                    continue
                if (
                    stripped
                    and indent <= def_indent
                    and stripped.startswith(boundary_prefixes)
                ):
                    break

        return best_start

    @staticmethod
    def _slice_source_code(
        source_bytes: bytes | None,
        start_byte: int | None,
        end_byte: int | None,
    ) -> str:
        """Slice raw source bytes for a node's byte range, including leading decorators.

        Args:
            source_bytes (bytes | None): Full file bytes.
            start_byte (int | None): Inclusive start byte offset.
            end_byte (int | None): Exclusive end byte offset.

        Returns:
            str: Decoded UTF-8 source slice, or an empty string if unavailable.
        """
        if source_bytes is None or start_byte is None or end_byte is None:
            return ""
        if start_byte < 0 or end_byte < start_byte:
            return ""
        effective_start = GraphService._expand_start_byte_for_decorators(
            source_bytes, start_byte
        )
        return source_bytes[effective_start:end_byte].decode("utf-8", errors="replace")

    def get_node_api_endpoints(self, node_uid: str) -> list[str]:
        """Return sorted API endpoint labels handled by a UAST node.

        Unmounted endpoints include their router variable name when available
        (e.g. ``GET /{username}/tier (unmounted on user_tier_router)``).

        Args:
            node_uid (str): Target node UID.

        Returns:
            list[str]: Sorted distinct endpoint labels.
        """
        cypher = """
        MATCH (:Node {uid: $node_uid})-[:HANDLES_API]->(ep:ApiEndpoint)
        RETURN DISTINCT coalesce(ep.signature, ep.raw) AS sig, ep.metadata AS meta
        """
        rows, _ = db.cypher_query(cypher, {"node_uid": node_uid})
        labels = {
            label
            for row in rows
            if row and (label := _format_api_endpoint_label(row[0], row[1]))
        }
        return sorted(labels)

    def get_direct_callers(
        self,
        target_node: UASTNodeModel,
        target_file: FileNodeModel | None,
        project_ids: list[int] | None = None,
        include_tests: bool = False,
        include_target_code: bool = True,
    ) -> tuple[str, list[dict[str, Any]]]:
        """Find direct (1-level, non-recursive) callers of a node with raw source code.

        Resolves each reference to its innermost enclosing ``Definition`` (so a call
        inside a method does not also duplicate the entire enclosing class), counts
        each caller's own direct incoming references within the allowed scope, attaches
        handled ``ApiEndpoint`` signatures via ``HANDLES_API``, and fetches all needed
        files from S3 in a single deduplicated batch.

        Args:
            target_node (UASTNodeModel): Target symbol node.
            target_file (FileNodeModel | None): File node containing the target symbol.
            project_ids (list[int] | None, optional): Allowed project IDs within the
                workspace scope. Defaults to None.
            include_tests (bool, optional): Include callers from test files when True.
                Defaults to False.
            include_target_code (bool, optional): Include raw source code for the target
                symbol. Defaults to True.

        Returns:
            tuple[str, list[dict[str, Any]]]: ``(target_raw_code, callers)`` where each
                caller dictionary includes ``node_id``, ``name``, ``file_path``,
                ``project_id``, ``start_row``, ``end_row``, ``call_lines``,
                ``caller_count``, ``api_endpoints``, plus ``raw_code`` when
                ``caller_count > 0`` or the caller handles an API endpoint, or compact
                ``summary`` (from summary/docstring/signature) for non-API leaf callers.
        """
        if project_ids is not None and len(project_ids) == 0:
            if not include_target_code:
                return "", []
            target_keys = (
                {target_file.source_code_key}
                if target_file and target_file.source_code_key
                else set()
            )
            file_blobs = self._read_s3_files(target_keys)
            target_bytes = (
                file_blobs.get(target_file.source_code_key)
                if target_file and target_file.source_code_key
                else None
            )
            target_code = self._slice_source_code(
                target_bytes, target_node.start_byte, target_node.end_byte
            )
            return target_code, []

        has_project_filter = project_ids is not None
        cypher = """
        MATCH (target:Node {uid: $node_uid})
        MATCH (target)-[:PARENT_OF*0..]->(member:Node)<-[:REFERENCE_TO]-(ref:Node)
        OPTIONAL MATCH (f:File {uid: ref.file_node_uid})
        OPTIONAL MATCH (p:Project)-[:INCLUDES]->(f)
        WHERE NOT (
            ref.file_node_uid = target.file_node_uid
            AND ref.start_byte >= target.start_byte
            AND ref.end_byte <= target.end_byte
        )
          AND (
            $has_project_filter = false
            OR p.uid IN $project_ids
          )
        OPTIONAL MATCH path = (enclosing:Definition)-[:PARENT_OF*0..]->(ref)
        WITH ref, f, p, enclosing,
             CASE
                 WHEN enclosing:Function THEN 0
                 WHEN enclosing:TypeDefinition THEN 1
                 ELSE 2
             END AS priority,
             length(path) AS depth
        ORDER BY priority ASC, depth ASC
        WITH ref, f, p, collect(enclosing)[0] AS innermost
        WITH
            coalesce(innermost.uid, ref.uid) AS caller_id,
            coalesce(innermost.name, ref.name) AS caller_name,
            coalesce(innermost.start_row, ref.start_row) AS start_row,
            coalesce(innermost.end_row, ref.end_row) AS end_row,
            coalesce(innermost.start_byte, ref.start_byte) AS start_byte,
            coalesce(innermost.end_byte, ref.end_byte) AS end_byte,
            innermost.signature AS signature,
            innermost.docstring AS docstring,
            innermost.summary AS summary,
            f.relative_path AS file_path,
            f.source_code_key AS source_code_key,
            p.uid AS project_id,
            collect(DISTINCT ref.start_row) AS call_lines,
            innermost
        OPTIONAL MATCH (innermost)<-[:REFERENCE_TO]-(caller_ref:Node)
        WHERE innermost IS NOT NULL
          AND NOT (
              caller_ref.file_node_uid = innermost.file_node_uid
              AND caller_ref.start_byte >= innermost.start_byte
              AND caller_ref.end_byte <= innermost.end_byte
          )
          AND (
              $has_project_filter = false
              OR EXISTS {
                  MATCH (cp:Project)-[:INCLUDES]->(cf:File {uid: caller_ref.file_node_uid})
                  WHERE cp.uid IN $project_ids
              }
          )
        WITH
            caller_id,
            caller_name,
            start_row,
            end_row,
            start_byte,
            end_byte,
            signature,
            docstring,
            summary,
            file_path,
            source_code_key,
            project_id,
            call_lines,
            innermost,
            count(DISTINCT caller_ref.uid) AS caller_count
        OPTIONAL MATCH (innermost)-[:HANDLES_API]->(ep:ApiEndpoint)
        WHERE innermost IS NOT NULL
        RETURN
            caller_id,
            caller_name,
            start_row,
            end_row,
            start_byte,
            end_byte,
            signature,
            docstring,
            summary,
            file_path,
            source_code_key,
            project_id,
            call_lines,
            caller_count,
            [
                item IN collect(DISTINCT {sig: coalesce(ep.signature, ep.raw), meta: ep.metadata})
                WHERE item.sig IS NOT NULL
            ] AS api_endpoints
        """
        rows, cols = db.cypher_query(
            cypher,
            {
                "node_uid": target_node.uid,
                "has_project_filter": has_project_filter,
                "project_ids": project_ids or [],
            },
        )

        raw_records: list[dict[str, Any]] = []
        s3_keys: set[str] = set()
        if include_target_code and target_file and target_file.source_code_key:
            s3_keys.add(target_file.source_code_key)

        seen_ids: set[str] = set()
        for row in rows:
            record = dict(zip(cols, row))
            caller_id = record.get("caller_id")
            if not caller_id or caller_id == target_node.uid or caller_id in seen_ids:
                continue
            seen_ids.add(caller_id)
            if not include_tests and self._is_test_path(record.get("file_path")):
                continue
            caller_count = int(record.get("caller_count") or 0)
            api_endpoints = _format_api_endpoint_entries(record.get("api_endpoints"))
            record["_api_endpoints"] = api_endpoints
            source_key = record.get("source_code_key")
            if (
                (caller_count > 0 or bool(api_endpoints))
                and isinstance(source_key, str)
                and source_key
            ):
                s3_keys.add(source_key)
            raw_records.append(record)

        file_blobs = self._read_s3_files(s3_keys)

        target_code = ""
        if include_target_code:
            target_bytes = (
                file_blobs.get(target_file.source_code_key)
                if target_file and target_file.source_code_key
                else None
            )
            target_code = self._slice_source_code(
                target_bytes, target_node.start_byte, target_node.end_byte
            )

        callers: list[dict[str, Any]] = []
        for record in raw_records:
            caller_count = int(record.get("caller_count") or 0)
            api_endpoints = record.get("_api_endpoints") or []
            call_lines_raw = record.get("call_lines") or []
            call_lines = sorted(
                int(line) + 1 for line in call_lines_raw if line is not None
            )
            raw_code: str | None = None
            summary: str | None = None
            if caller_count > 0 or api_endpoints:
                source_key = record.get("source_code_key")
                caller_bytes = (
                    file_blobs.get(source_key) if isinstance(source_key, str) else None
                )
                raw_code = self._slice_source_code(
                    caller_bytes,
                    record.get("start_byte"),
                    record.get("end_byte"),
                )
            else:
                summary = self._compact_summary(
                    record.get("summary"),
                    record.get("docstring"),
                    record.get("signature"),
                )
            callers.append(
                {
                    "node_id": str(record["caller_id"]),
                    "name": record.get("caller_name"),
                    "file_path": record.get("file_path"),
                    "project_id": record.get("project_id"),
                    "start_row": _line(record.get("start_row")),
                    "end_row": _line(record.get("end_row")),
                    "call_lines": call_lines,
                    "caller_count": caller_count,
                    "api_endpoints": api_endpoints,
                    "summary": summary,
                    "raw_code": raw_code,
                }
            )

        callers.sort(
            key=lambda item: (
                self._is_test_path(item.get("file_path")),
                not bool(item.get("api_endpoints")),
                -int(item.get("caller_count", 0)),
                item.get("file_path") or "",
                item.get("start_row") or 0,
            )
        )
        return target_code, callers

    @staticmethod
    def _is_test_path(path: str | None) -> bool:
        """Check whether a relative file path points to a test file.

        Args:
            path (str | None): Relative file path.

        Returns:
            bool: True if the path looks like a test file, False otherwise.
        """
        if not path:
            return False
        lowered = path.lower().replace("\\", "/")
        parts = lowered.split("/")
        filename = parts[-1]
        return (
            "tests" in parts
            or "test" in parts
            or "__tests__" in parts
            or filename.startswith("test_")
            or ".test." in filename
            or ".spec." in filename
        )

    @staticmethod
    def _compact_summary(
        summary: str | None,
        docstring: str | None,
        signature: str | None,
        max_chars: int = 180,
    ) -> str | None:
        """Build a concise one-line description for call hierarchy metadata.

        Prefers LLM ``summary``, falling back to the first non-empty line of
        ``docstring``, then ``signature``.

        Args:
            summary (str | None): LLM-generated summary.
            docstring (str | None): Raw symbol docstring.
            signature (str | None): Symbol signature.
            max_chars (int, optional): Maximum characters to retain. Defaults to 180.

        Returns:
            str | None: Compact summary text, or None if unavailable.
        """
        candidate: str | None = None
        if summary and summary.strip():
            candidate = " ".join(summary.strip().split())
        elif docstring and docstring.strip():
            for line in docstring.strip().splitlines():
                cleaned = line.strip().strip("\"'")
                if cleaned:
                    candidate = cleaned
                    break
        elif signature and signature.strip():
            candidate = " ".join(signature.strip().split())

        if not candidate:
            return None
        if len(candidate) > max_chars:
            return candidate[: max_chars - 3].rstrip() + "..."
        return candidate

    def get_direct_callees(
        self,
        target_node: UASTNodeModel,
        target_file: FileNodeModel | None,
        project_ids: list[int] | None = None,
        include_target_code: bool = True,
    ) -> tuple[str, list[dict[str, Any]]]:
        """Find direct (1-level, non-recursive) callees of a node with raw source code.

        Counts each callee's own direct outgoing callees within the allowed scope and
        fetches all needed files from S3 in a single deduplicated batch.

        Args:
            target_node (UASTNodeModel): Target symbol node.
            target_file (FileNodeModel | None): File node containing the target symbol.
            project_ids (list[int] | None, optional): Allowed project IDs within the
                workspace scope. Defaults to None.
            include_target_code (bool, optional): Include raw source code for the target
                symbol. Defaults to True.

        Returns:
            tuple[str, list[dict[str, Any]]]: ``(target_raw_code, callees)`` where each
                callee dictionary includes ``node_id``, ``name``, ``file_path``,
                ``project_id``, ``start_row``, ``end_row``, ``call_lines``,
                ``callee_count``, ``api_endpoints``, and ``raw_code``.
        """
        if project_ids is not None and len(project_ids) == 0:
            if not include_target_code:
                return "", []
            target_keys = (
                {target_file.source_code_key}
                if target_file and target_file.source_code_key
                else set()
            )
            file_blobs = self._read_s3_files(target_keys)
            target_bytes = (
                file_blobs.get(target_file.source_code_key)
                if target_file and target_file.source_code_key
                else None
            )
            target_code = self._slice_source_code(
                target_bytes, target_node.start_byte, target_node.end_byte
            )
            return target_code, []

        has_project_filter = project_ids is not None
        cypher = """
        MATCH (target:Node {uid: $node_uid})
        MATCH (target)-[:PARENT_OF*0..]->(ref:Node)-[:REFERENCE_TO]->(callee:Node)
        OPTIONAL MATCH (f:File {uid: callee.file_node_uid})
        OPTIONAL MATCH (p:Project)-[:INCLUDES]->(f)
        WHERE callee.uid <> target.uid
          AND NOT (
              callee.file_node_uid = target.file_node_uid
              AND callee.start_byte >= target.start_byte
              AND callee.end_byte <= target.end_byte
          )
          AND (
              $has_project_filter = false
              OR p.uid IN $project_ids
          )
        WITH
            callee,
            f,
            p,
            collect(DISTINCT ref.start_row) AS call_lines
        OPTIONAL MATCH (callee)-[:PARENT_OF*0..]->(:Node)-[:REFERENCE_TO]->(sub_callee:Node)
        WHERE sub_callee.uid <> callee.uid
          AND NOT (
              sub_callee.file_node_uid = callee.file_node_uid
              AND sub_callee.start_byte >= callee.start_byte
              AND sub_callee.end_byte <= callee.end_byte
          )
          AND (
              $has_project_filter = false
              OR EXISTS {
                  MATCH (sp:Project)-[:INCLUDES]->(sf:File {uid: sub_callee.file_node_uid})
                  WHERE sp.uid IN $project_ids
              }
          )
        WITH
            callee,
            f,
            p,
            call_lines,
            count(DISTINCT sub_callee.uid) AS callee_count
        OPTIONAL MATCH (callee)-[:HANDLES_API]->(ep:ApiEndpoint)
        RETURN
            callee.uid AS callee_id,
            callee.name AS callee_name,
            callee.start_row AS start_row,
            callee.end_row AS end_row,
            callee.start_byte AS start_byte,
            callee.end_byte AS end_byte,
            f.relative_path AS file_path,
            f.source_code_key AS source_code_key,
            p.uid AS project_id,
            call_lines,
            callee_count,
            [
                item IN collect(DISTINCT {sig: coalesce(ep.signature, ep.raw), meta: ep.metadata})
                WHERE item.sig IS NOT NULL
            ] AS api_endpoints
        """
        rows, cols = db.cypher_query(
            cypher,
            {
                "node_uid": target_node.uid,
                "has_project_filter": has_project_filter,
                "project_ids": project_ids or [],
            },
        )

        raw_records: list[dict[str, Any]] = []
        s3_keys: set[str] = set()
        if include_target_code and target_file and target_file.source_code_key:
            s3_keys.add(target_file.source_code_key)

        seen_ids: set[str] = set()
        for row in rows:
            record = dict(zip(cols, row))
            callee_id = record.get("callee_id")
            if not callee_id or callee_id == target_node.uid or callee_id in seen_ids:
                continue
            seen_ids.add(callee_id)
            source_key = record.get("source_code_key")
            if isinstance(source_key, str) and source_key:
                s3_keys.add(source_key)
            raw_records.append(record)

        file_blobs = self._read_s3_files(s3_keys)

        target_code = ""
        if include_target_code:
            target_bytes = (
                file_blobs.get(target_file.source_code_key)
                if target_file and target_file.source_code_key
                else None
            )
            target_code = self._slice_source_code(
                target_bytes, target_node.start_byte, target_node.end_byte
            )

        callees: list[dict[str, Any]] = []
        for record in raw_records:
            source_key = record.get("source_code_key")
            callee_bytes = (
                file_blobs.get(source_key) if isinstance(source_key, str) else None
            )
            call_lines_raw = record.get("call_lines") or []
            call_lines = sorted(
                int(line) + 1 for line in call_lines_raw if line is not None
            )
            api_endpoints = _format_api_endpoint_entries(record.get("api_endpoints"))
            callees.append(
                {
                    "node_id": str(record["callee_id"]),
                    "name": record.get("callee_name"),
                    "file_path": record.get("file_path"),
                    "project_id": record.get("project_id"),
                    "start_row": _line(record.get("start_row")),
                    "end_row": _line(record.get("end_row")),
                    "call_lines": call_lines,
                    "callee_count": int(record.get("callee_count") or 0),
                    "api_endpoints": api_endpoints,
                    "raw_code": self._slice_source_code(
                        callee_bytes,
                        record.get("start_byte"),
                        record.get("end_byte"),
                    ),
                }
            )

        callees.sort(
            key=lambda item: (
                item["call_lines"][0] if item["call_lines"] else 10**9,
                item.get("file_path") or "",
                item.get("start_row") or 0,
            )
        )
        return target_code, callees

    def _batch_hierarchy_neighbors(
        self,
        frontier_ids: list[str],
        direction: str,
        project_ids: list[int],
        include_tests: bool = False,
    ) -> dict[str, list[dict[str, Any]]]:
        """Fetch one BFS hop of incoming or outgoing neighbors for a batch of nodes.

        Args:
            frontier_ids (list[str]): Node UIDs at the current BFS level.
            direction (str): Either ``"incoming"`` (callers) or ``"outgoing"`` (callees).
            project_ids (list[int]): Authorized project IDs within the workspace.
            include_tests (bool, optional): Include neighbors from test files when True.
                Defaults to False.

        Returns:
            dict[str, list[dict[str, Any]]]: Mapping from source node UID to lightweight
                neighbor metadata dictionaries.
        """
        if not frontier_ids or not project_ids:
            return {}

        if direction == "incoming":
            cypher = """
            UNWIND $frontier_ids AS src_uid
            MATCH (target:Node {uid: src_uid})
            MATCH (target)-[:PARENT_OF*0..]->(member:Node)<-[:REFERENCE_TO]-(ref:Node)
            OPTIONAL MATCH (f:File {uid: ref.file_node_uid})
            OPTIONAL MATCH (p:Project)-[:INCLUDES]->(f)
            WHERE NOT (
                ref.file_node_uid = target.file_node_uid
                AND ref.start_byte >= target.start_byte
                AND ref.end_byte <= target.end_byte
            )
              AND p.uid IN $project_ids
            OPTIONAL MATCH path = (enclosing:Definition)-[:PARENT_OF*0..]->(ref)
            WITH src_uid, ref, f, p, enclosing,
                 CASE
                     WHEN enclosing:Function THEN 0
                     WHEN enclosing:TypeDefinition THEN 1
                     ELSE 2
                 END AS priority,
                 length(path) AS hop_depth
            ORDER BY priority ASC, hop_depth ASC
            WITH src_uid, ref, f, p, collect(enclosing)[0] AS innermost
            WITH
                src_uid,
                coalesce(innermost.uid, ref.uid) AS neighbor_id,
                coalesce(innermost.name, ref.name) AS name,
                coalesce(innermost.start_row, ref.start_row) AS start_row,
                innermost.signature AS signature,
                innermost.docstring AS docstring,
                innermost.summary AS summary,
                f.relative_path AS file_path,
                p.uid AS project_id,
                collect(DISTINCT ref.start_row) AS call_lines,
                innermost
            OPTIONAL MATCH (innermost)-[:HANDLES_API]->(ep:ApiEndpoint)
            WHERE innermost IS NOT NULL
            RETURN
                src_uid,
                neighbor_id,
                name,
                start_row,
                signature,
                docstring,
                summary,
                file_path,
                project_id,
                call_lines,
                [
                    item IN collect(DISTINCT {sig: coalesce(ep.signature, ep.raw), meta: ep.metadata})
                    WHERE item.sig IS NOT NULL
                ] AS api_endpoints
            """
        else:
            cypher = """
            UNWIND $frontier_ids AS src_uid
            MATCH (target:Node {uid: src_uid})
            MATCH (target)-[:PARENT_OF*0..]->(ref:Node)-[:REFERENCE_TO]->(callee:Node)
            OPTIONAL MATCH (f:File {uid: callee.file_node_uid})
            OPTIONAL MATCH (p:Project)-[:INCLUDES]->(f)
            WHERE callee.uid <> target.uid
              AND NOT (
                  callee.file_node_uid = target.file_node_uid
                  AND callee.start_byte >= target.start_byte
                  AND callee.end_byte <= target.end_byte
              )
              AND p.uid IN $project_ids
            WITH
                src_uid,
                callee,
                f,
                p,
                collect(DISTINCT ref.start_row) AS call_lines
            OPTIONAL MATCH (callee)-[:HANDLES_API]->(ep:ApiEndpoint)
            RETURN
                src_uid,
                callee.uid AS neighbor_id,
                callee.name AS name,
                callee.start_row AS start_row,
                callee.signature AS signature,
                callee.docstring AS docstring,
                callee.summary AS summary,
                f.relative_path AS file_path,
                p.uid AS project_id,
                call_lines,
                [
                    item IN collect(DISTINCT {sig: coalesce(ep.signature, ep.raw), meta: ep.metadata})
                    WHERE item.sig IS NOT NULL
                ] AS api_endpoints
            """

        rows, cols = db.cypher_query(
            cypher,
            {"frontier_ids": frontier_ids, "project_ids": project_ids},
        )
        grouped: dict[str, list[dict[str, Any]]] = {}
        seen_pairs: set[tuple[str, str]] = set()
        for row in rows:
            record = dict(zip(cols, row))
            src_uid = record.get("src_uid")
            neighbor_id = record.get("neighbor_id")
            if not src_uid or not neighbor_id or neighbor_id == src_uid:
                continue
            if not include_tests and self._is_test_path(record.get("file_path")):
                continue
            pair = (str(src_uid), str(neighbor_id))
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)
            api_endpoints = _format_api_endpoint_entries(record.get("api_endpoints"))
            call_lines_raw = record.get("call_lines") or []
            call_lines = sorted(
                int(line) + 1 for line in call_lines_raw if line is not None
            )
            grouped.setdefault(str(src_uid), []).append(
                {
                    "node_id": str(neighbor_id),
                    "name": record.get("name"),
                    "project_id": record.get("project_id"),
                    "file_path": record.get("file_path"),
                    "start_row": _line(record.get("start_row")),
                    "call_lines": call_lines,
                    "api_endpoints": api_endpoints,
                    "summary": self._compact_summary(
                        record.get("summary"),
                        record.get("docstring"),
                        record.get("signature"),
                    ),
                }
            )

        for neighbors in grouped.values():
            neighbors.sort(
                key=lambda item: (
                    self._is_test_path(item.get("file_path")),
                    not bool(item.get("api_endpoints")),
                    item.get("file_path") or "",
                    item.get("start_row") or 0,
                    item.get("name") or "",
                )
            )
        return grouped

    def _build_hierarchy_branch(
        self,
        root_uid: str,
        direction: str,
        project_ids: list[int],
        depth: int,
        max_nodes: int,
        include_tests: bool = False,
    ) -> dict[str, Any]:
        """Run bounded BFS in one direction and assemble a deduplicated hierarchy tree.

        Args:
            root_uid (str): Target node UID.
            direction (str): ``"incoming"`` or ``"outgoing"``.
            project_ids (list[int]): Authorized project IDs within the workspace.
            depth (int): Maximum hop depth to expand.
            max_nodes (int): Maximum unique related nodes to include.
            include_tests (bool, optional): Include nodes from test files when True.
                Defaults to False.

        Returns:
            dict[str, Any]: Dictionary with ``total_nodes``, ``truncated``, and ``tree``.
        """
        if not project_ids or depth <= 0 or max_nodes <= 0:
            return {"total_nodes": 0, "truncated": False, "tree": []}

        visited: set[str] = {root_uid}
        node_meta: dict[str, dict[str, Any]] = {}
        children_map: dict[str, list[str]] = {}
        edge_call_lines: dict[tuple[str, str], list[int]] = {}
        frontier: list[str] = [root_uid]
        truncated = False
        collected_count = 0

        for _ in range(depth):
            if not frontier or collected_count >= max_nodes:
                break
            neighbors_by_src = self._batch_hierarchy_neighbors(
                frontier_ids=frontier,
                direction=direction,
                project_ids=project_ids,
                include_tests=include_tests,
            )
            next_frontier: list[str] = []
            for src_uid in frontier:
                for neighbor in neighbors_by_src.get(src_uid, []):
                    n_id = neighbor["node_id"]
                    if n_id == root_uid:
                        continue
                    edge_call_lines[(src_uid, n_id)] = neighbor.get("call_lines") or []
                    if n_id in visited:
                        # Preserve edge as a reference stub without re-expanding
                        children_map.setdefault(src_uid, []).append(n_id)
                        continue
                    if collected_count >= max_nodes:
                        truncated = True
                        break
                    visited.add(n_id)
                    collected_count += 1
                    node_meta[n_id] = neighbor
                    children_map.setdefault(src_uid, []).append(n_id)
                    next_frontier.append(n_id)
                if truncated:
                    break
            frontier = next_frontier

        # Check if deeper nodes were cut off purely by the node cap
        if frontier and collected_count >= max_nodes and not truncated:
            more = self._batch_hierarchy_neighbors(
                frontier_ids=frontier[:10],
                direction=direction,
                project_ids=project_ids,
                include_tests=include_tests,
            )
            if any(
                n["node_id"] not in visited
                for neighbors in more.values()
                for n in neighbors
            ):
                truncated = True

        expanded: set[str] = set()

        def _assemble(
            uid: str, remaining_depth: int, parent_uid: str
        ) -> dict[str, Any]:
            meta = node_meta[uid]
            call_lines = edge_call_lines.get((parent_uid, uid), [])
            if uid in expanded:
                return {
                    "node_id": uid,
                    "name": meta.get("name"),
                    "project_id": meta.get("project_id"),
                    "file_path": meta.get("file_path"),
                    "start_row": meta.get("start_row"),
                    "call_lines": call_lines,
                    "api_endpoints": meta.get("api_endpoints") or [],
                    "summary": meta.get("summary"),
                    "seen_above": True,
                    "children": [],
                }
            expanded.add(uid)
            child_nodes: list[dict[str, Any]] = []
            if remaining_depth > 0:
                for child_uid in children_map.get(uid, []):
                    if child_uid in node_meta:
                        child_nodes.append(
                            _assemble(child_uid, remaining_depth - 1, uid)
                        )
            return {
                "node_id": uid,
                "name": meta.get("name"),
                "project_id": meta.get("project_id"),
                "file_path": meta.get("file_path"),
                "start_row": meta.get("start_row"),
                "call_lines": call_lines,
                "api_endpoints": meta.get("api_endpoints") or [],
                "summary": meta.get("summary"),
                "seen_above": False,
                "children": child_nodes,
            }

        tree = [
            _assemble(child_uid, depth - 1, root_uid)
            for child_uid in children_map.get(root_uid, [])
            if child_uid in node_meta
        ]
        return {
            "total_nodes": collected_count,
            "truncated": truncated,
            "tree": tree,
        }

    def get_call_hierarchy(
        self,
        target_node: UASTNodeModel,
        project_ids: list[int],
        direction: str = "both",
        depth: int = 3,
        max_nodes: int = 30,
        include_tests: bool = False,
    ) -> dict[str, Any]:
        """Build a compact multi-level call hierarchy around a target node.

        Traverses incoming callers and/or outgoing callees up to ``depth`` levels
        using BFS with cycle and diamond deduplication. Returns lightweight metadata
        only (no raw source code, zero S3 reads).

        Args:
            target_node (UASTNodeModel): Target symbol node.
            project_ids (list[int]): Authorized project IDs within the workspace.
            direction (str, optional): ``"both"``, ``"incoming"``, or ``"outgoing"``.
                Defaults to ``"both"``.
            depth (int, optional): Maximum call levels to traverse. Defaults to 3.
            max_nodes (int, optional): Maximum unique nodes per direction. Defaults to 30.
            include_tests (bool, optional): Include nodes from test files when True.
                Defaults to False.

        Returns:
            dict[str, Any]: Dictionary containing ``incoming`` and/or ``outgoing``
                hierarchy branches and ``target_summary``.
        """
        target_summary = self._compact_summary(
            getattr(target_node, "summary", None),
            target_node.docstring,
            getattr(target_node, "signature", None),
        )
        target_api_endpoints = self.get_node_api_endpoints(target_node.uid)
        result: dict[str, Any] = {
            "target_summary": target_summary,
            "target_api_endpoints": target_api_endpoints,
            "incoming": None,
            "outgoing": None,
        }
        if direction in ("both", "incoming"):
            result["incoming"] = self._build_hierarchy_branch(
                root_uid=target_node.uid,
                direction="incoming",
                project_ids=project_ids,
                depth=depth,
                max_nodes=max_nodes,
                include_tests=include_tests,
            )
        if direction in ("both", "outgoing"):
            result["outgoing"] = self._build_hierarchy_branch(
                root_uid=target_node.uid,
                direction="outgoing",
                project_ids=project_ids,
                depth=depth,
                max_nodes=max_nodes,
                include_tests=include_tests,
            )
        return result

    def get_unused_nodes_in_project(self, project_id: int) -> list[dict]:
        """
        Find functions, methods and classes in project that are not referenced anywhere.
        Only functions, methods and classes are checked.

        Args:
            project_id: ProjectNodeModel's uid

        Returns:
            ``list[dict]`` of unused nodes

        Raises:
            AppException:
                ErrorCode.RESOURCE_NOT_FOUND
        """
        self.get_project_node(project_id)
        return self._find_unused_nodes(
            _UNUSED_NODES_IN_PROJECT_QUERY, {"project_id": project_id}
        )

    def get_unused_nodes_in_file(self, file_id: str) -> list[dict]:
        """
        Find functions, methods and classes in file that are not referenced anywhere.
        Only functions, methods and classes are checked.

        Args:
            file_id: FileNodeModel's uid

        Returns:
            ``list[dict]`` of unused nodes

        Raises:
            AppException:
                ErrorCode.RESOURCE_NOT_FOUND
        """
        self.get_file_node(file_id)
        return self._find_unused_nodes(
            _UNUSED_NODES_IN_FILE_QUERY, {"file_id": file_id}
        )

    def _find_unused_nodes(self, query: str, params: dict) -> list[dict]:
        rows, _ = db.cypher_query(query, params, resolve_objects=True)
        nodes: list[UASTNodeModel] = [row[0] for row in rows]
        return [
            {
                "id": n.uid,
                "name": n.name,
                "file_id": n.file_node_uid,
                "node_type": n.node_type,
                "kind": getattr(n, "kind", None),
            }
            for n in nodes
        ]

    def list_api_endpoints_in_project(
        self,
        project_id: int,
        include_tests: bool = False,
        path_prefix: str | None = None,
    ) -> list[dict[str, Any]]:
        """List the API endpoints a project serves, sorted by protocol and signature.

        Args:
            project_id (int): ProjectNodeModel's uid.
            include_tests (bool, optional): Include endpoints in test files when True.
                Defaults to False.
            path_prefix (str | None, optional): Optional filter matched against either
                the endpoint signature/path or declaring file path. Defaults to None.

        Returns:
            list[dict[str, Any]]: Endpoints; ``details`` holds protocol-specific fields.

        Raises:
            AppException:
                ErrorCode.RESOURCE_NOT_FOUND
        """
        self.get_project_node(project_id)
        rows, _ = db.cypher_query(
            _API_ENDPOINTS_IN_PROJECT_QUERY,
            {"project_id": project_id},
            resolve_objects=True,
        )
        clean_filter = path_prefix.strip().lower() if path_prefix else ""
        result = []
        for endpoint, handler_uid, handler_row, file_path, caller_count in rows:
            if not include_tests and self._is_test_path(file_path):
                continue
            if clean_filter:
                sig_text = (endpoint.signature or endpoint.raw or "").lower()
                file_text = (file_path or "").lower()
                if clean_filter not in sig_text and clean_filter not in file_text:
                    continue
            metadata = endpoint.metadata or {}
            result.append(
                {
                    "id": endpoint.uid,
                    "protocol": endpoint.protocol,
                    "signature": endpoint.signature,
                    "framework": endpoint.framework,
                    "file_id": endpoint.file_node_uid,
                    "file_path": file_path,
                    "handler_node_id": handler_uid,
                    "handler_name": metadata.get("handler"),
                    "start_line": _line(handler_row),
                    "caller_count": caller_count,
                    "details": _api_details(endpoint, ApiEndpointNodeModel),
                    "metadata": metadata,
                }
            )
        return sorted(result, key=lambda e: (e["protocol"], e["signature"] or ""))

    def list_api_calls_in_project(self, project_id: int) -> list[dict[str, Any]]:
        """
        List the API calls a project makes, in source order, with the endpoints they
        resolve to.

        Args:
            project_id: ProjectNodeModel's uid

        Returns:
            ``list[dict]`` of calls; ``details`` holds the protocol-specific fields

        Raises:
            AppException:
                ErrorCode.RESOURCE_NOT_FOUND
        """
        self.get_project_node(project_id)
        rows, _ = db.cypher_query(
            _API_CALLS_IN_PROJECT_QUERY,
            {"project_id": project_id},
            resolve_objects=True,
        )
        result = []
        for call, call_uid, call_row, file_path, targets in rows:
            metadata = call.metadata or {}
            result.append(
                {
                    "id": call.uid,
                    "protocol": call.protocol,
                    "signature": call.signature,
                    "library": call.library,
                    "target_hint": call.target_hint,
                    "is_dynamic": bool(call.is_dynamic),
                    "file_id": call.file_node_uid,
                    "file_path": file_path,
                    "call_node_id": call_uid,
                    "scope": metadata.get("scope"),
                    "start_line": _line(call_row),
                    "targets": sorted(targets, key=lambda t: -(t["confidence"] or 0)),
                    "details": _api_details(call, ApiCallNodeModel),
                    "metadata": metadata,
                }
            )
        return sorted(
            result, key=lambda c: (c["file_path"] or "", c["start_line"] or 0, c["id"])
        )


def _api_details(node: ApiNodeModel, role: type[ApiNodeModel]) -> dict[str, Any]:
    """Protocol-specific properties: those the concrete class adds to its role class
    (``RestEndpointNodeModel`` -> ``http_method``, ``path``, ``path_params``), so a new
    protocol model shows up here without touching the API."""

    common = role.defined_properties(rels=False)
    return {
        name: getattr(node, name)
        for name in type(node).defined_properties(rels=False)
        if name not in common
    }


def _parse_metadata(raw_meta: Any) -> dict[str, Any]:
    """Decode an ``ApiEndpoint.metadata`` value returned from raw Cypher or neomodel.

    Args:
        raw_meta (Any): Dict, JSON-encoded string, or None.

    Returns:
        dict[str, Any]: Parsed metadata dictionary, or empty dict if unavailable.
    """
    if isinstance(raw_meta, dict):
        return raw_meta
    if isinstance(raw_meta, str) and raw_meta:
        try:
            parsed = json.loads(raw_meta)
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            return {}
    return {}


def _extract_router_var_name(router_ref: Any) -> str | None:
    """Extract a short router variable identifier from a SCIP symbol or fallback string.

    Args:
        router_ref (Any): Value of ``metadata["router"]``.

    Returns:
        str | None: Short identifier (e.g. ``user_tier_router``), or None if unavailable.
    """
    if not isinstance(router_ref, str) or not router_ref:
        return None
    tail = router_ref.rsplit("/", 1)[-1].strip()
    tail = tail.rstrip(".()")
    if "#" in tail:
        tail = tail.rsplit("#", 1)[-1]
    return tail if tail.isidentifier() else None


def _format_api_endpoint_label(sig: Any, raw_meta: Any) -> str | None:
    """Format an API endpoint label, annotating unmounted routes with their router var.

    Args:
        sig (Any): Endpoint signature or raw path text.
        raw_meta (Any): Endpoint metadata (dict or JSON string).

    Returns:
        str | None: Formatted endpoint label, or None if ``sig`` is empty.
    """
    if not sig:
        return None
    label = str(sig)
    meta = _parse_metadata(raw_meta)
    if meta.get("mounted") is False:
        router_var = _extract_router_var_name(meta.get("router"))
        if router_var:
            return f"{label} (unmounted on {router_var})"
        return f"{label} (unmounted)"
    return label


def _format_api_endpoint_entries(entries: Any) -> list[str]:
    """Format a Cypher list of ``{sig, meta}`` endpoint maps into sorted distinct labels.

    Args:
        entries (Any): List of dicts or strings returned from Cypher.

    Returns:
        list[str]: Sorted distinct endpoint labels.
    """
    if not isinstance(entries, list):
        return []
    labels: set[str] = set()
    for item in entries:
        if isinstance(item, dict):
            label = _format_api_endpoint_label(item.get("sig"), item.get("meta"))
        else:
            label = str(item) if item else None
        if label:
            labels.add(label)
    return sorted(labels)


def _line(row: int | None) -> int | None:
    """0-based UAST row -> 1-based line."""

    return row + 1 if row is not None else None
