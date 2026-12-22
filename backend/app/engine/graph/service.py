"""Read project graphs owned by active roots."""

import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Any, cast

from botocore.exceptions import BotoCoreError, ClientError
from mypy_boto3_s3 import S3Client
from neomodel import db

from app.core import AppException, ErrorCode
from app.core.config import settings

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
WHERE p.uid > 0 AND d.file_node_uid = f.uid AND d.kind IN ["function", "method", "class"]
  AND NOT EXISTS {
    MATCH (d)-[:PARENT_OF*0..]->(member)<-[:REFERENCE_TO]-(r)
    MATCH (p)-[:INCLUDES]->(:File {uid: r.file_node_uid})
    WHERE member.file_node_uid = f.uid AND NOT (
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
MATCH (p:Project {uid: $project_id, status: "ACTIVE"})-[:INCLUDES]->(f:File)
      -[:DECLARE]->()-[:PARENT_OF*0..]->(d:Definition)
"""
    + _UNUSED_NODES_CONDITION
)

_UNUSED_NODES_IN_FILE_QUERY = (
    """
MATCH (p:Project {status: "ACTIVE"})-[:INCLUDES]->(f:File {uid: $file_id})
      -[:DECLARE]->()-[:PARENT_OF*0..]->(d:Definition)
"""
    + _UNUSED_NODES_CONDITION
)

_API_ENDPOINTS_IN_PROJECT_QUERY = """
MATCH (p:Project {uid: $project_id, status: "ACTIVE"})-[:EXPOSES_API]->(e:ApiEndpoint)
WHERE p.uid > 0
OPTIONAL MATCH (p)-[:INCLUDES]->(f:File {uid: e.file_node_uid})
WITH p, e, f WHERE e.file_node_uid IS NULL OR f IS NOT NULL
OPTIONAL MATCH (h:Node)-[:HANDLES_API]->(e)
WHERE EXISTS { MATCH (p)-[:INCLUDES]->(:File {uid: h.file_node_uid}) }
RETURN e, h.uid, h.start_row, f.relative_path
"""
"""Detected endpoints of a project and their handler locations."""

_API_CALLS_IN_PROJECT_QUERY = """
MATCH (p:Project {uid: $project_id, status: "ACTIVE"})-[:HAS_API_CALL]->(c:ApiCall)
WHERE p.uid > 0
OPTIONAL MATCH (p)-[:INCLUDES]->(f:File {uid: c.file_node_uid})
WITH p, c, f WHERE c.file_node_uid IS NULL OR f IS NOT NULL
OPTIONAL MATCH (n:Node)-[:MAKES_API_CALL]->(c)
WHERE EXISTS { MATCH (p)-[:INCLUDES]->(:File {uid: n.file_node_uid}) }
RETURN c, n.uid, n.start_row, f.relative_path
ORDER BY f.relative_path, n.start_byte, c.signature, c.uid
"""
"""Detected API calls of a project and their code locations."""


class GraphService:
    """Read active code and API maps within the caller's authorized project scope."""

    @staticmethod
    def active_project_ids(project_ids: list[int]) -> list[int]:
        """Intersect SQL permissions with positive, published graph roots."""
        if not project_ids:
            return []
        rows, _ = db.cypher_query(
            """
            MATCH (p:Project {status: 'ACTIVE'})
            WHERE p.uid > 0 AND p.uid IN $ids
            RETURN p.uid
            """,
            {"ids": project_ids},
        )
        return [uid for (uid,) in rows]

    def __init__(self, s3_client: S3Client):
        self.s3_client = s3_client

    def get_uast_node(self, node_id: str) -> UASTNodeModel:
        """
        Raises:
            AppException:
                ErrorCode.RESOURCE_NOT_FOUND
        """
        rows, _ = db.cypher_query(
            """
            MATCH (n:Node {uid: $uid})
            MATCH (p:Project {status: 'ACTIVE'})-[:INCLUDES]->(:File {uid: n.file_node_uid})
            WHERE p.uid > 0 RETURN n
        """,
            {"uid": node_id},
            resolve_objects=True,
        )
        if not rows:
            raise AppException(ErrorCode.RESOURCE_NOT_FOUND)
        return cast(UASTNodeModel, rows[0][0])

    def get_project_node(self, project_id: int) -> ProjectNodeModel:
        """
        Raises:
            AppException:
                ErrorCode.RESOURCE_NOT_FOUND
        """
        if project_id <= 0:
            raise AppException(ErrorCode.RESOURCE_NOT_FOUND)
        project_node: ProjectNodeModel | None = ProjectNodeModel.nodes.get_or_none(uid=project_id, status="ACTIVE")
        if project_node is None:
            raise AppException(ErrorCode.RESOURCE_NOT_FOUND)
        return project_node

    def get_file_node(self, file_id: str) -> FileNodeModel:
        """
        Raises:
            AppException:
                ErrorCode.RESOURCE_NOT_FOUND
        """
        rows, _ = db.cypher_query(
            """
            MATCH (p:Project {status: 'ACTIVE'})-[:INCLUDES]->(f:File {uid: $uid})
            WHERE p.uid > 0 RETURN f
        """,
            {"uid": file_id},
            resolve_objects=True,
        )
        if not rows:
            raise AppException(ErrorCode.RESOURCE_NOT_FOUND)
        return cast(FileNodeModel, rows[0][0])

    def get_file_project_id(self, file_id: str) -> int | None:
        """Resolve the owning Project UID for a File node.

        Args:
            file_id (str): File node UID.

        Returns:
            int | None: Owning project UID, or None if unlinked.
        """
        rows, _ = db.cypher_query(
            """
            MATCH (p:Project {status: 'ACTIVE'})-[:INCLUDES]->(f:File {uid: $file_id})
            WHERE p.uid > 0 RETURN p.uid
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
            MATCH (p:Project {status: 'ACTIVE'})-[:INCLUDES]->(f:File {uid: n.file_node_uid})
            WHERE p.uid > 0 RETURN p.uid
            LIMIT 1
            """,
            {"node_uid": node_uid},
        )
        if not rows or rows[0][0] is None:
            return None
        return int(rows[0][0])

    def list_files_in_projects(self, project_id: int) -> list[tuple[str, str]]:
        """List relative paths and file IDs in the active graph, if published."""
        rows, _ = db.cypher_query(
            """
            MATCH (p:Project {uid: $id, status: 'ACTIVE'})-[:INCLUDES]->(f:File)
            WHERE p.uid > 0 AND f.relative_path IS NOT NULL
            RETURN f.relative_path, f.uid
        """,
            {"id": project_id},
        )
        return [(path, uid) for path, uid in rows]

    def find_files_by_path(
        self,
        query: str,
        project_ids: list[int],
        limit: int = 5,
    ) -> list[FileNodeModel]:
        """Find FileNodeModels matching a path or name query.

        Args:
            query (str): File name, relative path, or partial path query.
            project_ids: Authorized active project IDs.
            limit (int, optional): Maximum number of files to return. Defaults to 5.

        Returns:
            list[FileNodeModel]: List of matched FileNodeModel instances.
        """
        clean_query = query.strip().lstrip("/")
        if not clean_query:
            return []

        if not project_ids:
            return []

        params: dict[str, Any] = {
            "query": clean_query,
            "project_ids": project_ids,
            "limit": limit,
        }

        # Step 1: Exact, Suffix, or Filename match
        cypher = """
        MATCH (p:Project {status: 'ACTIVE'})-[:INCLUDES]->(f:File)
        WHERE p.uid > 0 AND p.uid IN $project_ids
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
        LIMIT $limit
        """
        rows, _ = db.cypher_query(cypher, params, resolve_objects=True)
        file_nodes: list[FileNodeModel] = [row[0] for row in rows if isinstance(row[0], FileNodeModel)]

        # Step 2: Fallback substring match if no exact/suffix match found
        if not file_nodes:
            fallback_cypher = """
            MATCH (p:Project {status: 'ACTIVE'})-[:INCLUDES]->(f:File)
            WHERE p.uid > 0 AND p.uid IN $project_ids
              AND (
                toLower(f.name) CONTAINS toLower($query)
                OR toLower(f.relative_path) CONTAINS toLower($query)
              )
            RETURN f
            LIMIT $limit
            """
            fb_rows, _ = db.cypher_query(fallback_cypher, params, resolve_objects=True)
            file_nodes = [row[0] for row in fb_rows if isinstance(row[0], FileNodeModel)]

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
                if c.file_node_uid == file_id and isinstance(c, (TypeDefinitionNodeModel, FunctionNodeModel)):
                    children_res.append(_build_node_dict(c))
            children_res.sort(key=lambda item: item.get("start_row") or 0)

            node_dict: dict[str, Any] = {
                "id": n.uid,
                "type": getattr(n, "kind", n.node_type),
                "signature": getattr(n, "signature", None) or n.name,
                "start_row": n.start_row,
                "end_row": n.end_row,
            }
            if children_res:
                node_dict["children"] = children_res
            return node_dict

        nodes: list[UASTNodeModel] = file_node.children.all()
        result: list[dict[str, Any]] = []
        for node in nodes:
            if node.file_node_uid == file_id and isinstance(node, (TypeDefinitionNodeModel, FunctionNodeModel)):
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

        s3_client = self.s3_client
        response = s3_client.get_object(Bucket=settings.s3.bucket, Key=file_node.source_code_key)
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
        return source_bytes[node.start_byte : node.end_byte].decode("utf-8")

    def get_nodes_source_metadata(self, node_ids: list[str]) -> dict[str, dict[str, Any]]:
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
        MATCH (p:Project {status: 'ACTIVE'})-[:INCLUDES]->(f:File {uid: n.file_node_uid})
        WHERE p.uid > 0
        RETURN
            p.uid AS project_id,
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
            record = dict(zip(cols, row, strict=True))
            nid = record.get("node_id")
            if nid:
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
            key for meta in nodes_meta if isinstance((key := meta.get("source_code_key")), str) and key
        }
        file_blobs = self._read_s3_files(s3_keys)
        result: dict[str, str] = {}
        for meta in nodes_meta:
            nid = meta.get("node_id")
            if not nid:
                continue
            source_key = meta.get("source_code_key")
            source_bytes = file_blobs.get(source_key) if isinstance(source_key, str) else None
            result[str(nid)] = self._slice_source_code(
                source_bytes,
                meta.get("start_byte"),
                meta.get("end_byte"),
            )
        return result

    def find_usage(self, node_id: str) -> list[dict]:
        """Find references within the authorized node's own graph."""
        return self._references(node_id, "MATCH (n)<-[:REFERENCE_TO]-(r:Node)")

    def find_callees(self, node_uid: str) -> list[dict]:
        """Find callees of the node and its descendants in the same graph."""
        return self._references(
            node_uid,
            """
            MATCH (n)-[:PARENT_OF*0..]->(ref:Node)-[:REFERENCE_TO]->(r:Node)
            WHERE ref.file_node_uid = n.file_node_uid
        """,
        )

    def _references(self, uid: str, traversal: str) -> list[dict]:
        rows, cols = db.cypher_query(
            """
            MATCH (n:Node {uid: $uid})
            MATCH (p:Project {status: 'ACTIVE'})-[:INCLUDES]->(:File {uid: n.file_node_uid})
            WHERE p.uid > 0
        """
            + traversal
            + """
            MATCH (p)-[:INCLUDES]->(:File {uid: r.file_node_uid})
            RETURN r.uid AS id, r.name AS name, r.file_node_uid AS file_id, r.node_type AS node_type, r.kind AS kind
        """,
            {"uid": uid},
        )
        return [dict(zip(cols, row, strict=True)) for row in rows]

    def find_symbol_definitions(
        self,
        symbol: str,
        project_ids: list[int],
        file_query: str | None = None,
        limit: int = 5,
    ) -> list[tuple[UASTNodeModel, FileNodeModel]]:
        """Find definition nodes and their parent files matching a symbol name.

        Args:
            symbol (str): Symbol name (function, class, method).
            file_query (str | None, optional): Optional file name or path filter. Defaults to None.
            project_ids: Authorized active project IDs.
            limit (int, optional): Maximum definitions to return. Defaults to 5.

        Returns:
            list[tuple[UASTNodeModel, FileNodeModel]]: List of (definition_node, file_node) tuples.
        """
        clean_symbol = symbol.strip()
        if not clean_symbol:
            return []

        if not project_ids:
            return []

        clean_file = file_query.strip().lstrip("/") if file_query else ""
        has_file_filter = bool(clean_file)

        params: dict[str, Any] = {
            "symbol": clean_symbol,
            "project_ids": project_ids,
            "has_file_filter": has_file_filter,
            "file_query": clean_file,
            "limit": limit,
        }

        cypher = """
        MATCH (p:Project {status: 'ACTIVE'})-[:INCLUDES]->(f:File)-[:DECLARE]->()-[:PARENT_OF*0..]->(d:Definition)
        WHERE p.uid > 0 AND p.uid IN $project_ids
          AND d.file_node_uid = f.uid
          AND ($has_file_filter = false
               OR f.relative_path = $file_query
               OR f.relative_path ENDS WITH ('/' + $file_query)
               OR $file_query ENDS WITH ('/' + f.relative_path)
               OR f.name = $file_query
               OR toLower(f.relative_path) ENDS WITH toLower('/' + $file_query)
               OR toLower($file_query) ENDS WITH toLower('/' + f.relative_path))
          AND (d.name = $symbol OR toLower(d.name) = toLower($symbol))
        WITH d, f,
             CASE WHEN d.name = $symbol THEN 0 ELSE 1 END AS exact_rank
        ORDER BY exact_rank ASC, f.relative_path ASC, d.start_row ASC
        RETURN d, f
        LIMIT $limit
        """
        rows, _ = db.cypher_query(cypher, params, resolve_objects=True)
        results: list[tuple[UASTNodeModel, FileNodeModel]] = []
        for row in rows:
            if len(row) >= 2 and isinstance(row[0], UASTNodeModel) and isinstance(row[1], FileNodeModel):
                results.append((row[0], row[1]))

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

        s3_client = self.s3_client
        bucket = settings.s3.bucket

        def _fetch_one(key: str) -> tuple[str, bytes | None]:
            try:
                response = s3_client.get_object(Bucket=bucket, Key=key)
                return key, response["Body"].read()
            except (ClientError, BotoCoreError, OSError) as exc:
                logger.warning("Failed to fetch source code key '%s' from S3: %s", key, exc)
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
    def _slice_source_code(
        source_bytes: bytes | None,
        start_byte: int | None,
        end_byte: int | None,
    ) -> str:
        """Slice raw source bytes for a node's byte range.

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
        return source_bytes[start_byte:end_byte].decode("utf-8", errors="replace")

    def get_node_api_endpoints(self, node_uid: str) -> list[str]:
        """Return sorted API endpoint signatures handled by a UAST node.

        Args:
            node_uid (str): Target node UID.

        Returns:
            list[str]: Sorted distinct endpoint signatures (e.g. ``["POST /login/access-token"]``).
        """
        cypher = """
        MATCH (n:Node {uid: $node_uid})-[:HANDLES_API]->(ep:ApiEndpoint)<-[:EXPOSES_API]-(p:Project {status: 'ACTIVE'})
        MATCH (p)-[:INCLUDES]->(:File {uid: n.file_node_uid})
        WHERE p.uid > 0
        RETURN DISTINCT coalesce(ep.signature, ep.raw) AS endpoint
        """
        rows, _ = db.cypher_query(cypher, {"node_uid": node_uid})
        return sorted(str(row[0]) for row in rows if row and row[0])

    def get_direct_callers(
        self,
        target_node: UASTNodeModel,
        target_file: FileNodeModel | None,
        project_ids: list[int],
        include_tests: bool = False,
        include_target_code: bool = True,
        max_total_chars: int = 10000,
    ) -> tuple[str, list[dict[str, Any]]]:
        """Find direct (1-level, non-recursive) callers of a node with capped raw source code.

        Resolves each reference to its innermost enclosing ``Definition`` (so a call
        inside a method does not also duplicate the entire enclosing class), counts
        each caller's own direct incoming references within the allowed scope (respecting
        ``include_tests``), attaches handled ``ApiEndpoint`` signatures via ``HANDLES_API``,
        and fetches all needed files from S3 in a single deduplicated batch while capping
        total ``raw_code`` characters to ``max_total_chars``.

        Args:
            target_node (UASTNodeModel): Target symbol node.
            target_file (FileNodeModel | None): File node containing the target symbol.
            project_ids (list[int]): Authorized active project IDs.
            include_tests (bool, optional): Include callers from test files when True.
                Defaults to False.
            include_target_code (bool, optional): Include raw source code for the target
                symbol. Defaults to True.
            max_total_chars (int, optional): Maximum combined ``raw_code`` characters
                across target and callers before falling back to compact ``summary``.
                Defaults to 10000.

        Returns:
            tuple[str, list[dict[str, Any]]]: ``(target_raw_code, callers)`` where each
                caller dictionary includes ``node_id``, ``name``, ``file_path``,
                ``project_id``, ``start_row``, ``end_row``, ``call_lines``,
                ``caller_count``, ``api_endpoints``, plus ``raw_code`` when
                ``caller_count > 0`` or the caller handles an API endpoint (and within
                ``max_total_chars``), or compact ``summary`` otherwise.
        """
        if not project_ids or self.get_node_project_id(target_node.uid) not in project_ids:
            return "", []
        if target_file and target_file.uid != target_node.file_node_uid:
            raise AppException(ErrorCode.RESOURCE_NOT_FOUND)
        cypher = """
        MATCH (target:Node {uid: $node_uid})
        MATCH (owner:Project {status: 'ACTIVE'})-[:INCLUDES]->(:File {uid: target.file_node_uid})
        WHERE owner.uid > 0 AND owner.uid IN $project_ids
        MATCH (target)-[:PARENT_OF*0..]->(member:Node)<-[:REFERENCE_TO]-(ref:Node)
        MATCH (p:Project {status: 'ACTIVE'})-[:INCLUDES]->(f:File {uid: ref.file_node_uid})
        WHERE p.uid > 0 AND member.file_node_uid = target.file_node_uid
          AND NOT (
            ref.file_node_uid = target.file_node_uid
            AND ref.start_byte >= target.start_byte
            AND ref.end_byte <= target.end_byte
        )
          AND p.uid IN $project_ids
        MATCH path = (enclosing:Definition)-[:PARENT_OF*0..]->(ref)
        WHERE enclosing.file_node_uid = f.uid
        WITH ref, f, p, enclosing,
             CASE
                 WHEN enclosing:Function THEN 0
                 WHEN enclosing:TypeDefinition THEN 1
                 ELSE 2
             END AS priority,
             length(path) AS depth
        ORDER BY priority ASC, depth ASC
        WITH ref, f, p, collect(enclosing)[0] AS innermost
        WHERE innermost IS NOT NULL
        WITH
            innermost.uid AS caller_id,
            innermost.name AS caller_name,
            innermost.start_row AS start_row,
            innermost.end_row AS end_row,
            innermost.start_byte AS start_byte,
            innermost.end_byte AS end_byte,
            innermost.signature AS signature,
            innermost.docstring AS docstring,
            innermost.summary AS summary,
            f.relative_path AS file_path,
            f.source_code_key AS source_code_key,
            p.uid AS project_id,
            collect(DISTINCT ref.start_row) AS call_lines,
            innermost
        OPTIONAL MATCH (innermost)<-[:REFERENCE_TO]-(caller_ref:Node),
                       (cp:Project {status: 'ACTIVE'})-[:INCLUDES]->(cf:File {uid: caller_ref.file_node_uid})
        WHERE NOT (
              caller_ref.file_node_uid = innermost.file_node_uid
              AND caller_ref.start_byte >= innermost.start_byte
              AND caller_ref.end_byte <= innermost.end_byte
          )
          AND cp.uid > 0 AND cp.uid IN $project_ids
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
            collect(
                DISTINCT CASE WHEN caller_ref IS NOT NULL THEN [caller_ref.uid, cf.relative_path] END
            ) AS caller_refs
        OPTIONAL MATCH (innermost)-[:HANDLES_API]->(ep:ApiEndpoint)
            <-[:EXPOSES_API]-(:Project {uid: project_id, status: 'ACTIVE'})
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
            caller_refs,
            [sig IN collect(DISTINCT coalesce(ep.signature, ep.raw)) WHERE sig IS NOT NULL] AS api_endpoints
        """
        rows, cols = db.cypher_query(
            cypher,
            {
                "node_uid": target_node.uid,
                "project_ids": project_ids,
            },
        )

        raw_records: list[dict[str, Any]] = []
        s3_keys: set[str] = set()
        if include_target_code and target_file and target_file.source_code_key:
            s3_keys.add(target_file.source_code_key)

        seen_ids: set[str] = set()
        for row in rows:
            record = dict(zip(cols, row, strict=True))
            caller_id = record.get("caller_id")
            if not caller_id or caller_id == target_node.uid or caller_id in seen_ids:
                continue
            seen_ids.add(caller_id)
            if not include_tests and self._is_test_path(record.get("file_path")):
                continue
            if "caller_refs" in record:
                caller_refs = record.get("caller_refs") or []
                if include_tests:
                    caller_count = len({r[0] for r in caller_refs if isinstance(r, list) and r and r[0]})
                else:
                    caller_count = len(
                        {
                            r[0]
                            for r in caller_refs
                            if isinstance(r, list) and len(r) >= 2 and r[0] and not self._is_test_path(r[1])
                        }
                    )
            else:
                caller_count = int(record.get("caller_count") or 0)
            api_endpoints = sorted(str(ep) for ep in (record.get("api_endpoints") or []) if ep)
            record["_caller_count"] = caller_count
            record["_api_endpoints"] = api_endpoints
            source_key = record.get("source_code_key")
            if (caller_count > 0 or bool(api_endpoints)) and isinstance(source_key, str) and source_key:
                s3_keys.add(source_key)
            raw_records.append(record)

        raw_records.sort(
            key=lambda item: (
                self._is_test_path(item.get("file_path")),
                not bool(item.get("_api_endpoints")),
                -int(item.get("_caller_count", 0)),
                item.get("file_path") or "",
                item.get("start_row") or 0,
            )
        )

        file_blobs = self._read_s3_files(s3_keys)

        target_code = ""
        if include_target_code:
            target_bytes = (
                file_blobs.get(target_file.source_code_key) if target_file and target_file.source_code_key else None
            )
            target_code = self._slice_source_code(target_bytes, target_node.start_byte, target_node.end_byte)

        used_chars = len(target_code)
        callers: list[dict[str, Any]] = []
        for record in raw_records:
            caller_count = int(record.get("_caller_count") or 0)
            api_endpoints = record.get("_api_endpoints") or []
            call_lines_raw = record.get("call_lines") or []
            call_lines = sorted(int(line) for line in call_lines_raw if line is not None)
            raw_code: str | None = None
            summary: str | None = None
            if (caller_count > 0 or api_endpoints) and used_chars < max_total_chars:
                source_key = record.get("source_code_key")
                caller_bytes = file_blobs.get(source_key) if isinstance(source_key, str) else None
                candidate_code = self._slice_source_code(
                    caller_bytes,
                    record.get("start_byte"),
                    record.get("end_byte"),
                )
                if candidate_code and (used_chars + len(candidate_code) <= max_total_chars):
                    raw_code = candidate_code
                    used_chars += len(candidate_code)
            if not raw_code:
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
                    "start_row": record.get("start_row"),
                    "end_row": record.get("end_row"),
                    "call_lines": call_lines,
                    "caller_count": caller_count,
                    "api_endpoints": api_endpoints,
                    "summary": summary,
                    "raw_code": raw_code,
                }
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
        project_ids: list[int],
        include_tests: bool = False,
        include_target_code: bool = True,
        max_total_chars: int = 10000,
    ) -> tuple[str, list[dict[str, Any]]]:
        """Find direct (1-level, non-recursive) callees of a node with capped raw source code.

        Counts each callee's own direct outgoing callees within the allowed scope
        (respecting ``include_tests``) and fetches all needed files from S3 in a single
        deduplicated batch while capping total ``raw_code`` characters to ``max_total_chars``.

        Args:
            target_node (UASTNodeModel): Target symbol node.
            target_file (FileNodeModel | None): File node containing the target symbol.
            project_ids (list[int]): Authorized active project IDs.
            include_tests (bool, optional): Include callees from test files when True.
                Defaults to False.
            include_target_code (bool, optional): Include raw source code for the target
                symbol. Defaults to True.
            max_total_chars (int, optional): Maximum combined ``raw_code`` characters
                across target and callees before falling back to compact ``summary``.
                Defaults to 10000.

        Returns:
            tuple[str, list[dict[str, Any]]]: ``(target_raw_code, callees)`` where each
                callee dictionary includes ``node_id``, ``name``, ``file_path``,
                ``project_id``, ``start_row``, ``end_row``, ``call_lines``,
                ``callee_count``, ``api_endpoints``, plus ``raw_code`` (within
                ``max_total_chars``) or compact ``summary``.
        """
        if not project_ids or self.get_node_project_id(target_node.uid) not in project_ids:
            return "", []
        if target_file and target_file.uid != target_node.file_node_uid:
            raise AppException(ErrorCode.RESOURCE_NOT_FOUND)
        cypher = """
        MATCH (target:Node {uid: $node_uid})
        MATCH (owner:Project {status: 'ACTIVE'})-[:INCLUDES]->(:File {uid: target.file_node_uid})
        WHERE owner.uid > 0 AND owner.uid IN $project_ids
        MATCH (target)-[:PARENT_OF*0..]->(ref:Node)-[:REFERENCE_TO]->(callee:Node)
        MATCH (p:Project {status: 'ACTIVE'})-[:INCLUDES]->(f:File {uid: callee.file_node_uid})
        WHERE p.uid > 0 AND ref.file_node_uid = target.file_node_uid
          AND callee.uid <> target.uid
          AND NOT (
              callee.file_node_uid = target.file_node_uid
              AND callee.start_byte >= target.start_byte
              AND callee.end_byte <= target.end_byte
          )
          AND p.uid IN $project_ids
        WITH
            callee,
            f,
            p,
            collect(DISTINCT ref.start_row) AS call_lines
        OPTIONAL MATCH (callee)-[:PARENT_OF*0..]->(:Node)-[:REFERENCE_TO]->(sub_callee:Node),
                       (sp:Project {status: 'ACTIVE'})-[:INCLUDES]->(sf:File {uid: sub_callee.file_node_uid})
        WHERE sub_callee.uid <> callee.uid
          AND NOT (
              sub_callee.file_node_uid = callee.file_node_uid
              AND sub_callee.start_byte >= callee.start_byte
              AND sub_callee.end_byte <= callee.end_byte
          )
          AND sp.uid > 0 AND sp.uid IN $project_ids
        WITH
            callee,
            f,
            p,
            call_lines,
            collect(
                DISTINCT CASE WHEN sub_callee IS NOT NULL THEN [sub_callee.uid, sf.relative_path] END
            ) AS callee_refs
        OPTIONAL MATCH (callee)-[:HANDLES_API]->(ep:ApiEndpoint)<-[:EXPOSES_API]-(p)
        RETURN
            callee.uid AS callee_id,
            callee.name AS callee_name,
            callee.start_row AS start_row,
            callee.end_row AS end_row,
            callee.start_byte AS start_byte,
            callee.end_byte AS end_byte,
            callee.signature AS signature,
            callee.docstring AS docstring,
            callee.summary AS summary,
            f.relative_path AS file_path,
            f.source_code_key AS source_code_key,
            p.uid AS project_id,
            call_lines,
            callee_refs,
            [sig IN collect(DISTINCT coalesce(ep.signature, ep.raw)) WHERE sig IS NOT NULL] AS api_endpoints
        """
        rows, cols = db.cypher_query(
            cypher,
            {
                "node_uid": target_node.uid,
                "project_ids": project_ids,
            },
        )

        raw_records: list[dict[str, Any]] = []
        s3_keys: set[str] = set()
        if include_target_code and target_file and target_file.source_code_key:
            s3_keys.add(target_file.source_code_key)

        seen_ids: set[str] = set()
        for row in rows:
            record = dict(zip(cols, row, strict=True))
            callee_id = record.get("callee_id")
            if not callee_id or callee_id == target_node.uid or callee_id in seen_ids:
                continue
            seen_ids.add(callee_id)
            if not include_tests and self._is_test_path(record.get("file_path")):
                continue
            if "callee_refs" in record:
                callee_refs = record.get("callee_refs") or []
                if include_tests:
                    callee_count = len({r[0] for r in callee_refs if isinstance(r, list) and r and r[0]})
                else:
                    callee_count = len(
                        {
                            r[0]
                            for r in callee_refs
                            if isinstance(r, list) and len(r) >= 2 and r[0] and not self._is_test_path(r[1])
                        }
                    )
            else:
                callee_count = int(record.get("callee_count") or 0)
            call_lines_raw = record.get("call_lines") or []
            record["_call_lines"] = sorted(int(line) for line in call_lines_raw if line is not None)
            record["_callee_count"] = callee_count
            record["_api_endpoints"] = sorted(str(ep) for ep in (record.get("api_endpoints") or []) if ep)
            source_key = record.get("source_code_key")
            if isinstance(source_key, str) and source_key:
                s3_keys.add(source_key)
            raw_records.append(record)

        raw_records.sort(
            key=lambda item: (
                item["_call_lines"][0] if item["_call_lines"] else 10**9,
                item.get("file_path") or "",
                item.get("start_row") or 0,
            )
        )

        file_blobs = self._read_s3_files(s3_keys)

        target_code = ""
        if include_target_code:
            target_bytes = (
                file_blobs.get(target_file.source_code_key) if target_file and target_file.source_code_key else None
            )
            target_code = self._slice_source_code(target_bytes, target_node.start_byte, target_node.end_byte)

        used_chars = len(target_code)
        callees: list[dict[str, Any]] = []
        for record in raw_records:
            raw_code: str | None = None
            summary: str | None = None
            if used_chars < max_total_chars:
                source_key = record.get("source_code_key")
                callee_bytes = file_blobs.get(source_key) if isinstance(source_key, str) else None
                candidate_code = self._slice_source_code(
                    callee_bytes,
                    record.get("start_byte"),
                    record.get("end_byte"),
                )
                if candidate_code and (used_chars + len(candidate_code) <= max_total_chars):
                    raw_code = candidate_code
                    used_chars += len(candidate_code)
            if not raw_code:
                summary = self._compact_summary(
                    record.get("summary"),
                    record.get("docstring"),
                    record.get("signature"),
                )
            callees.append(
                {
                    "node_id": str(record["callee_id"]),
                    "name": record.get("callee_name"),
                    "file_path": record.get("file_path"),
                    "project_id": record.get("project_id"),
                    "start_row": record.get("start_row"),
                    "end_row": record.get("end_row"),
                    "call_lines": record["_call_lines"],
                    "callee_count": int(record["_callee_count"]),
                    "api_endpoints": record["_api_endpoints"],
                    "summary": summary,
                    "raw_code": raw_code,
                }
            )

        return target_code, callees

    def get_unlinked_outgoing_calls(
        self,
        target_node: UASTNodeModel,
        target_file: FileNodeModel | None,
        project_ids: list[int],
        max_per_symbol: int = 15,
    ) -> list[dict[str, Any]]:
        """Find AST ``:Call`` nodes inside ``target_node`` that have no outgoing SCIP edge.

        Provides factual AST evidence for dynamic outgoing calls (e.g. ``engine.get_template()``)
        that SCIP could not statically resolve to a definition.

        Args:
            target_node (UASTNodeModel): Target symbol node.
            target_file (FileNodeModel | None): Pre-resolved file node containing ``target_node``.
            project_ids (list[int]): Authorized active project IDs.
            max_per_symbol (int, optional): Maximum call sites to list per symbol before
                omitting the list and reporting only the total count. Defaults to 15.

        Returns:
            list[dict[str, Any]]: Per-symbol unlinked call groups with ``symbol``,
                ``total_count``, ``omitted``, and ``sites``.
        """
        if not project_ids or self.get_node_project_id(target_node.uid) not in project_ids:
            return []
        cypher = """
        MATCH (target:Node {uid: $node_uid})
        MATCH (p:Project {status: 'ACTIVE'})-[:INCLUDES]->(f:File {uid: target.file_node_uid})
        WHERE p.uid > 0 AND p.uid IN $project_ids
        MATCH (target)-[:PARENT_OF*0..]->(c:Node:Call)
        WHERE c.file_node_uid = target.file_node_uid
          AND NOT (c)-[:REFERENCE_TO]->()
        RETURN
            c.name AS sym_name,
            c.subject AS subject,
            c.start_row AS line,
            f.relative_path AS file_path,
            p.uid AS project_id
        """
        rows, cols = db.cypher_query(
            cypher,
            {"node_uid": target_node.uid, "project_ids": project_ids},
        )

        grouped: dict[str, list[dict[str, Any]]] = {}
        seen_keys: set[tuple[str, str, int, str]] = set()
        fallback_path = target_file.relative_path if target_file else None
        for row in rows:
            record = dict(zip(cols, row, strict=True))
            sym_name = str(record.get("sym_name") or "").strip()
            if not sym_name or (sym_name.startswith("__") and sym_name.endswith("__")):
                continue
            file_path = str(record.get("file_path") or fallback_path or "")
            if not file_path:
                continue
            line = int(record["line"]) if record.get("line") is not None else 0
            subject = str(record.get("subject") or "")
            dedup_key = (sym_name, file_path, line, subject)
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)
            grouped.setdefault(sym_name, []).append(
                {
                    "file_path": file_path,
                    "line": line if line > 0 else None,
                    "enclosing_name": target_node.name,
                    "enclosing_id": target_node.uid,
                    "subject": subject or None,
                    "project_id": record.get("project_id"),
                }
            )

        results: list[dict[str, Any]] = []
        for sym_name in sorted(grouped):
            sites = grouped[sym_name]
            sites.sort(key=lambda s: (s["file_path"], s["line"] or 0))
            total = len(sites)
            if total > max_per_symbol:
                results.append(
                    {
                        "symbol": sym_name,
                        "total_count": total,
                        "omitted": True,
                        "sites": [],
                    }
                )
            else:
                results.append(
                    {
                        "symbol": sym_name,
                        "total_count": total,
                        "omitted": False,
                        "sites": sites,
                    }
                )
        return results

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
            MATCH (owner:Project {status: 'ACTIVE'})-[:INCLUDES]->(:File {uid: target.file_node_uid})
            WHERE owner.uid > 0 AND owner.uid IN $project_ids
            MATCH (target)-[:PARENT_OF*0..]->(member:Node)<-[:REFERENCE_TO]-(ref:Node)
            MATCH (p:Project {status: 'ACTIVE'})-[:INCLUDES]->(f:File {uid: ref.file_node_uid})
            WHERE p.uid > 0 AND member.file_node_uid = target.file_node_uid
              AND NOT (
                ref.file_node_uid = target.file_node_uid
                AND ref.start_byte >= target.start_byte
                AND ref.end_byte <= target.end_byte
            )
              AND p.uid IN $project_ids
            MATCH path = (enclosing:Definition)-[:PARENT_OF*0..]->(ref)
            WHERE enclosing.file_node_uid = f.uid
            WITH src_uid, ref, f, p, enclosing,
                 CASE
                     WHEN enclosing:Function THEN 0
                     WHEN enclosing:TypeDefinition THEN 1
                     ELSE 2
                 END AS priority,
                 length(path) AS hop_depth
            ORDER BY priority ASC, hop_depth ASC
            WITH src_uid, ref, f, p, collect(enclosing)[0] AS innermost
            WHERE innermost IS NOT NULL
            WITH
                src_uid,
                innermost.uid AS neighbor_id,
                innermost.name AS name,
                innermost.start_row AS start_row,
                innermost.start_byte AS start_byte,
                innermost.end_byte AS end_byte,
                innermost.signature AS signature,
                innermost.docstring AS docstring,
                innermost.summary AS summary,
                f.relative_path AS file_path,
                f.source_code_key AS source_code_key,
                p.uid AS project_id,
                collect(DISTINCT ref.start_row) AS call_lines,
                innermost
            OPTIONAL MATCH (innermost)-[:HANDLES_API]->(ep:ApiEndpoint)
            <-[:EXPOSES_API]-(:Project {uid: project_id, status: 'ACTIVE'})
            RETURN
                src_uid,
                neighbor_id,
                name,
                start_row,
                start_byte,
                end_byte,
                signature,
                docstring,
                summary,
                file_path,
                source_code_key,
                project_id,
                call_lines,
                [sig IN collect(DISTINCT coalesce(ep.signature, ep.raw)) WHERE sig IS NOT NULL] AS api_endpoints
            """
        else:
            cypher = """
            UNWIND $frontier_ids AS src_uid
            MATCH (target:Node {uid: src_uid})
            MATCH (owner:Project {status: 'ACTIVE'})-[:INCLUDES]->(:File {uid: target.file_node_uid})
            WHERE owner.uid > 0 AND owner.uid IN $project_ids
            MATCH (target)-[:PARENT_OF*0..]->(ref:Node)-[:REFERENCE_TO]->(callee:Node)
            MATCH (p:Project {status: 'ACTIVE'})-[:INCLUDES]->(f:File {uid: callee.file_node_uid})
            WHERE p.uid > 0 AND ref.file_node_uid = target.file_node_uid
              AND callee.uid <> target.uid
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
            OPTIONAL MATCH (callee)-[:HANDLES_API]->(ep:ApiEndpoint)<-[:EXPOSES_API]-(p)
            RETURN
                src_uid,
                callee.uid AS neighbor_id,
                callee.name AS name,
                callee.start_row AS start_row,
                callee.start_byte AS start_byte,
                callee.end_byte AS end_byte,
                callee.signature AS signature,
                callee.docstring AS docstring,
                callee.summary AS summary,
                f.relative_path AS file_path,
                f.source_code_key AS source_code_key,
                p.uid AS project_id,
                call_lines,
                [sig IN collect(DISTINCT coalesce(ep.signature, ep.raw)) WHERE sig IS NOT NULL] AS api_endpoints
            """

        rows, cols = db.cypher_query(
            cypher,
            {"frontier_ids": frontier_ids, "project_ids": project_ids},
        )
        grouped: dict[str, list[dict[str, Any]]] = {}
        seen_pairs: set[tuple[str, str]] = set()
        for row in rows:
            record = dict(zip(cols, row, strict=True))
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
            api_endpoints = sorted(str(ep) for ep in (record.get("api_endpoints") or []) if ep)
            call_lines_raw = record.get("call_lines") or []
            call_lines = sorted(int(line) for line in call_lines_raw if line is not None)
            grouped.setdefault(str(src_uid), []).append(
                {
                    "node_id": str(neighbor_id),
                    "name": record.get("name"),
                    "project_id": record.get("project_id"),
                    "file_path": record.get("file_path"),
                    "start_row": record.get("start_row"),
                    "start_byte": record.get("start_byte"),
                    "end_byte": record.get("end_byte"),
                    "source_code_key": record.get("source_code_key"),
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
        depth_truncated = False
        has_more_ids: set[str] = set()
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

        # Check if deeper nodes were cut off by either the node cap or the depth limit
        if frontier:
            more = self._batch_hierarchy_neighbors(
                frontier_ids=frontier[:50],
                direction=direction,
                project_ids=project_ids,
                include_tests=include_tests,
            )
            for src_uid, neighbors in more.items():
                if any(n["node_id"] not in visited for n in neighbors):
                    has_more_ids.add(src_uid)
            if has_more_ids:
                if collected_count >= max_nodes:
                    truncated = True
                else:
                    depth_truncated = True

        expanded: set[str] = set()

        def _assemble(uid: str, remaining_depth: int, parent_uid: str) -> dict[str, Any]:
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
                    "has_more": False,
                    "children": [],
                }
            expanded.add(uid)
            child_nodes: list[dict[str, Any]] = []
            if remaining_depth > 0:
                for child_uid in children_map.get(uid, []):
                    if child_uid in node_meta:
                        child_nodes.append(_assemble(child_uid, remaining_depth - 1, uid))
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
                "has_more": (not child_nodes and uid in has_more_ids),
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
            "depth_truncated": depth_truncated,
            "tree": tree,
            "_node_meta": node_meta,
        }

    def _attach_hierarchy_code(
        self,
        target_node: UASTNodeModel,
        target_file: FileNodeModel | None,
        branches: list[dict[str, Any] | None],
        max_total_chars: int = 16000,
    ) -> str:
        """Fetch S3 blobs in one batch and attach ``raw_code`` to key hierarchy nodes.

        Populates ``raw_code`` for the target symbol, depth-1 neighbors, API endpoint
        handlers, and leaf nodes (nodes without children and not ``seen_above``),
        stopping once ``max_total_chars`` is reached so responses stay compact.
        """
        resolved_target_file = target_file
        if resolved_target_file is None and target_node.file_node_uid:
            try:
                resolved_target_file = self.get_file_node(target_node.file_node_uid)
            except AppException:
                resolved_target_file = None

        s3_keys: set[str] = set()
        if resolved_target_file and resolved_target_file.source_code_key:
            s3_keys.add(resolved_target_file.source_code_key)

        prioritized_nodes: list[tuple[int, dict[str, Any], dict[str, Any]]] = []
        for branch in branches:
            if not branch:
                continue
            node_meta: dict[str, dict[str, Any]] = branch.get("_node_meta") or {}

            def _collect(
                nodes: list[dict[str, Any]],
                level: int,
                meta_map: dict[str, dict[str, Any]] = node_meta,
            ) -> None:
                for node in nodes:
                    children = node.get("children") or []
                    is_seen = bool(node.get("seen_above"))
                    is_api = bool(node.get("api_endpoints"))
                    is_leaf = not children and not is_seen
                    if not is_seen and (level == 1 or is_api or is_leaf):
                        meta = meta_map.get(node["node_id"])
                        if meta:
                            key = meta.get("source_code_key")
                            if isinstance(key, str) and key:
                                s3_keys.add(key)
                            priority = 0 if level == 1 else (1 if is_api else 2)
                            prioritized_nodes.append((priority, node, meta))
                    if children:
                        _collect(children, level + 1, meta_map)

            _collect(branch.get("tree") or [], 1)

        prioritized_nodes.sort(key=lambda item: item[0])

        file_blobs = self._read_s3_files(s3_keys)
        target_bytes = (
            file_blobs.get(resolved_target_file.source_code_key)
            if resolved_target_file and resolved_target_file.source_code_key
            else None
        )
        target_raw_code = self._slice_source_code(target_bytes, target_node.start_byte, target_node.end_byte)
        used_chars = len(target_raw_code)

        for _, node, meta in prioritized_nodes:
            if used_chars >= max_total_chars:
                break
            key = meta.get("source_code_key")
            blob = file_blobs.get(key) if isinstance(key, str) else None
            code = self._slice_source_code(blob, meta.get("start_byte"), meta.get("end_byte"))
            if code and (used_chars + len(code) <= max_total_chars):
                node["raw_code"] = code
                used_chars += len(code)

        return target_raw_code

    def get_unlinked_call_sites(
        self,
        symbol_names: list[str],
        project_ids: list[int],
        exclude_node_ids: set[str] | None = None,
        include_tests: bool = False,
        max_per_symbol: int = 15,
    ) -> list[dict[str, Any]]:
        """Find AST ``:Call`` nodes matching ``symbol_names`` that have no outgoing SCIP edge.

        Uses the existing ``Node(name)`` index without mutating or guessing graph edges,
        giving callers factual AST evidence for dynamic dispatch sites (e.g. untyped
        receivers like ``user.get_session_auth_hash()``).

        Args:
            symbol_names (list[str]): Candidate symbol names (typically target or leaf names).
            project_ids (list[int]): Authorized active project IDs.
            exclude_node_ids (set[str] | None, optional): Enclosing definition UIDs already
                present in the call tree to avoid duplicating known callers. Defaults to None.
            include_tests (bool, optional): Include test files when True. Defaults to False.
            max_per_symbol (int, optional): Maximum call sites to list per symbol before
                omitting the list and reporting only the total count. Defaults to 15.

        Returns:
            list[dict[str, Any]]: Per-symbol unlinked call groups with ``symbol``,
                ``total_count``, ``omitted``, and ``sites``.
        """
        filtered_names = sorted(
            {
                name.strip()
                for name in symbol_names
                if name and len(name.strip()) > 2 and not (name.startswith("__") and name.endswith("__"))
            }
        )
        if not filtered_names or not project_ids:
            return []

        excluded = exclude_node_ids or set()
        cypher = """
        UNWIND $names AS sym_name
        MATCH (c:Node:Call {name: sym_name})
        WHERE NOT (c)-[:REFERENCE_TO]->()
        MATCH (p:Project {status: 'ACTIVE'})-[:INCLUDES]->(f:File {uid: c.file_node_uid})
        WHERE p.uid > 0 AND p.uid IN $project_ids
        OPTIONAL MATCH path = (enclosing:Definition)-[:PARENT_OF*0..]->(c)
        WHERE enclosing.file_node_uid = f.uid
        WITH sym_name, c, f, p, enclosing,
             CASE
                 WHEN enclosing:Function THEN 0
                 WHEN enclosing:TypeDefinition THEN 1
                 ELSE 2
             END AS priority,
             length(path) AS hop_depth
        ORDER BY priority ASC, hop_depth ASC
        WITH sym_name, c, f, p, collect(enclosing)[0] AS innermost
        RETURN
            sym_name,
            c.subject AS subject,
            c.start_row AS line,
            f.relative_path AS file_path,
            p.uid AS project_id,
            innermost.uid AS enclosing_id,
            innermost.name AS enclosing_name
        """
        rows, cols = db.cypher_query(
            cypher,
            {"names": filtered_names, "project_ids": project_ids},
        )

        grouped: dict[str, list[dict[str, Any]]] = {}
        seen_keys: set[tuple[str, str, int, str, str]] = set()
        for row in rows:
            record = dict(zip(cols, row, strict=True))
            sym_name = str(record.get("sym_name") or "")
            file_path = record.get("file_path")
            if not sym_name or not file_path:
                continue
            if not include_tests and self._is_test_path(file_path):
                continue
            enclosing_id = record.get("enclosing_id")
            if enclosing_id and str(enclosing_id) in excluded:
                continue
            line = int(record["line"]) if record.get("line") is not None else 0
            enclosing_name = str(record.get("enclosing_name") or "")
            subject = str(record.get("subject") or "")
            dedup_key = (sym_name, str(file_path), line, enclosing_name, subject)
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)
            grouped.setdefault(sym_name, []).append(
                {
                    "file_path": str(file_path),
                    "line": line if line > 0 else None,
                    "enclosing_name": enclosing_name or None,
                    "enclosing_id": str(enclosing_id) if enclosing_id else None,
                    "subject": subject or None,
                    "project_id": record.get("project_id"),
                }
            )

        results: list[dict[str, Any]] = []
        for sym_name in sorted(grouped):
            sites = grouped[sym_name]
            sites.sort(key=lambda s: (s["file_path"], s["line"] or 0, s["enclosing_name"] or ""))
            total = len(sites)
            if total > max_per_symbol:
                results.append(
                    {
                        "symbol": sym_name,
                        "total_count": total,
                        "omitted": True,
                        "sites": [],
                    }
                )
            else:
                results.append(
                    {
                        "symbol": sym_name,
                        "total_count": total,
                        "omitted": False,
                        "sites": sites,
                    }
                )
        return results

    def get_module_importers(
        self,
        file_paths: list[str],
        symbol_names: list[str],
        project_ids: list[int],
        exclude_file_paths: set[str] | None = None,
        include_tests: bool = False,
        limit: int = 30,
    ) -> list[dict[str, Any]]:
        """Find files that import modules or symbols related to the hierarchy but are not in the call tree.

        Reads persisted ``:Import`` AST nodes directly to surface dynamic-loading trails
        (such as ``from django.core import signing``) without creating speculative call edges.

        Args:
            file_paths (list[str]): Relative file paths of target and leaf/key hierarchy nodes.
            symbol_names (list[str]): Non-trivial symbol names to match in ``imported_names``.
            project_ids (list[int]): Authorized active project IDs.
            exclude_file_paths (set[str] | None, optional): File paths already represented in
                the call tree. Defaults to None.
            include_tests (bool, optional): Include test files when True. Defaults to False.
            limit (int, optional): Maximum number of importing files to return. Defaults to 30.

        Returns:
            list[dict[str, Any]]: Importing files with ``file_path``, ``project_id``, and
                ``imports`` (formatted import strings).
        """
        if not project_ids or (not file_paths and not symbol_names):
            return []

        dotted_tails: set[str] = set()
        slash_tails: set[str] = set()
        parent_leaf_pairs: list[dict[str, str]] = []
        seen_pairs: set[tuple[str, str]] = set()
        generic_stems = {
            "__init__",
            "index",
            "base",
            "utils",
            "common",
            "models",
            "views",
            "forms",
            "admin",
            "urls",
            "types",
            "constants",
            "exceptions",
            "helpers",
        }

        for raw_path in file_paths:
            if not raw_path:
                continue
            normalized = raw_path.replace("\\", "/").lstrip("/")
            for ext in (".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"):
                if normalized.endswith(ext):
                    normalized = normalized[: -len(ext)]
                    break
            parts = [part for part in normalized.split("/") if part]
            if parts and parts[-1] in ("__init__", "index"):
                parts = parts[:-1]
            if len(parts) < 2:
                continue
            leaf = parts[-1]
            parent = parts[-2]
            if leaf in generic_stems:
                continue
            dotted_tails.add(f"{parent}.{leaf}")
            slash_tails.add(f"{parent}/{leaf}")
            pair = (parent, leaf)
            if pair not in seen_pairs:
                seen_pairs.add(pair)
                parent_leaf_pairs.append({"parent": parent, "leaf": leaf})

        clean_symbols = sorted(
            {name.strip() for name in symbol_names if name and len(name.strip()) >= 5 and not name.startswith("_")}
        )
        if not dotted_tails and not parent_leaf_pairs and not clean_symbols:
            return []

        excluded_files = exclude_file_paths or set()
        cypher = """
        MATCH (p:Project {status: 'ACTIVE'})-[:INCLUDES]->(f:File)-[:DECLARE]->(imp:Node:Import)
        WHERE p.uid > 0 AND p.uid IN $project_ids
          AND NOT f.relative_path IN $exclude_files
          AND (
              (imp.module_path IS NOT NULL AND (
                  ANY(dt IN $dotted_tails WHERE imp.module_path = dt OR imp.module_path ENDS WITH ('.' + dt))
                  OR ANY(st IN $slash_tails WHERE imp.module_path = st OR imp.module_path ENDS WITH ('/' + st))
              ))
              OR (imp.imported_names IS NOT NULL AND (
                  ANY(pl IN $parent_leaf_pairs WHERE
                      pl.leaf IN imp.imported_names
                      AND (
                          imp.module_path = pl.parent
                          OR imp.module_path ENDS WITH ('.' + pl.parent)
                          OR imp.module_path = '.'
                      )
                  )
                  OR ANY(sym IN $symbols WHERE sym IN imp.imported_names)
              ))
          )
        RETURN
            f.relative_path AS file_path,
            p.uid AS project_id,
            imp.module_path AS module_path,
            imp.imported_names AS imported_names
        """
        rows, cols = db.cypher_query(
            cypher,
            {
                "project_ids": project_ids,
                "exclude_files": list(excluded_files),
                "dotted_tails": list(dotted_tails),
                "slash_tails": list(slash_tails),
                "parent_leaf_pairs": parent_leaf_pairs,
                "symbols": clean_symbols,
            },
        )

        by_file: dict[str, dict[str, Any]] = {}
        for row in rows:
            record = dict(zip(cols, row, strict=True))
            file_path = record.get("file_path")
            if not file_path:
                continue
            file_path_str = str(file_path)
            if not include_tests and self._is_test_path(file_path_str):
                continue
            mod_path = str(record.get("module_path") or "")
            imp_names = [str(n) for n in (record.get("imported_names") or []) if n]
            if mod_path and imp_names:
                imp_label = f"from {mod_path} import {', '.join(imp_names)}"
            elif mod_path:
                imp_label = f"import {mod_path}"
            else:
                imp_label = ", ".join(imp_names)
            if not imp_label:
                continue
            entry = by_file.setdefault(
                file_path_str,
                {
                    "file_path": file_path_str,
                    "project_id": record.get("project_id"),
                    "imports": [],
                },
            )
            if imp_label not in entry["imports"]:
                entry["imports"].append(imp_label)

        importers = sorted(by_file.values(), key=lambda item: item["file_path"])
        return importers[:limit]

    def get_call_hierarchy(
        self,
        target_node: UASTNodeModel,
        project_ids: list[int],
        direction: str = "both",
        depth: int = 3,
        max_nodes: int = 100,
        include_tests: bool = False,
        include_code: bool = False,
        target_file: FileNodeModel | None = None,
    ) -> dict[str, Any]:
        """Build a compact multi-level call hierarchy around a target node.

        Traverses incoming callers and/or outgoing callees up to ``depth`` levels
        using BFS with cycle and diamond deduplication. By default returns lightweight
        metadata only (no raw source code, zero S3 reads); when ``include_code=True``,
        fetches S3 files in a single batch and attaches ``raw_code`` for the target,
        depth-1 neighbors, API handlers, and leaf nodes.

        Args:
            target_node (UASTNodeModel): Target symbol node.
            project_ids (list[int]): Authorized project IDs within the workspace.
            direction (str, optional): ``"both"``, ``"incoming"``, or ``"outgoing"``.
                Defaults to ``"both"``.
            depth (int, optional): Maximum call levels to traverse. Defaults to 3.
            max_nodes (int, optional): Maximum unique nodes per direction. Defaults to 100.
            include_tests (bool, optional): Include nodes from test files when True.
                Defaults to False.
            include_code (bool, optional): Include raw source code for target, depth-1
                neighbors, API handlers, and leaf nodes. Defaults to False.
            target_file (FileNodeModel | None, optional): Pre-resolved target file node.
                Defaults to None.

        Returns:
            dict[str, Any]: Dictionary containing ``incoming`` and/or ``outgoing``
                hierarchy branches, ``target_summary``, and optional ``target_raw_code``.
        """
        if not project_ids or self.get_node_project_id(target_node.uid) not in project_ids:
            raise AppException(ErrorCode.RESOURCE_NOT_FOUND)
        target_summary = self._compact_summary(
            getattr(target_node, "summary", None),
            target_node.docstring,
            getattr(target_node, "signature", None),
        )
        target_api_endpoints = self.get_node_api_endpoints(target_node.uid)
        result: dict[str, Any] = {
            "target_summary": target_summary,
            "target_api_endpoints": target_api_endpoints,
            "target_raw_code": None,
            "incoming": None,
            "outgoing": None,
            "unlinked_calls": [],
            "module_importers": [],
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
        if include_code:
            result["target_raw_code"] = (
                self._attach_hierarchy_code(
                    target_node=target_node,
                    target_file=target_file,
                    branches=[result["incoming"], result["outgoing"]],
                )
                or None
            )

        incoming_branch = result["incoming"]
        if isinstance(incoming_branch, dict):
            leaf_names: list[str] = []
            leaf_files: list[str] = []
            tree_node_ids: set[str] = {target_node.uid}
            tree_file_paths: set[str] = set()
            if target_file and target_file.relative_path:
                tree_file_paths.add(target_file.relative_path)
                leaf_files.append(target_file.relative_path)

            def _gather_incoming_leaves(nodes: list[dict[str, Any]], level: int) -> None:
                for node in nodes:
                    nid = node.get("node_id")
                    if nid:
                        tree_node_ids.add(str(nid))
                    fpath = node.get("file_path")
                    if fpath:
                        tree_file_paths.add(str(fpath))
                    children = node.get("children") or []
                    is_seen = bool(node.get("seen_above"))
                    has_more = bool(node.get("has_more"))
                    if level == 1 and fpath:
                        leaf_files.append(str(fpath))
                    if not children and not is_seen and not has_more:
                        if node.get("name"):
                            leaf_names.append(str(node["name"]))
                        if fpath:
                            leaf_files.append(str(fpath))
                    if children:
                        _gather_incoming_leaves(children, level + 1)

            incoming_tree = incoming_branch.get("tree") or []
            if incoming_tree:
                _gather_incoming_leaves(incoming_tree, 1)
            elif target_node.name:
                leaf_names.append(target_node.name)

            result["unlinked_calls"] = self.get_unlinked_call_sites(
                symbol_names=leaf_names,
                project_ids=project_ids,
                exclude_node_ids=tree_node_ids,
                include_tests=include_tests,
            )
            result["module_importers"] = self.get_module_importers(
                file_paths=leaf_files,
                symbol_names=leaf_names,
                project_ids=project_ids,
                exclude_file_paths=tree_file_paths,
                include_tests=include_tests,
            )

        for branch_key in ("incoming", "outgoing"):
            branch = result[branch_key]
            if isinstance(branch, dict):
                branch.pop("_node_meta", None)
        return result

    def get_unused_nodes_in_project(self, project_id: int) -> list[dict]:
        """
        Find functions, methods and classes in project that are not referenced anywhere.
        Only functions, methods and classes are checked.

        Args:
            project_id: ProjectNodeModel's uid

        Returns:
            ``list[dict]`` of unused nodes
        """
        return self._find_unused_nodes(_UNUSED_NODES_IN_PROJECT_QUERY, {"project_id": project_id})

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
        return self._find_unused_nodes(_UNUSED_NODES_IN_FILE_QUERY, {"file_id": file_id})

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

    def list_api_endpoints_in_project(self, project_id: int) -> list[dict[str, Any]]:
        """
        List the API endpoints a project serves, sorted by protocol and signature.

        Args:
            project_id: ProjectNodeModel's uid

        Returns:
            ``list[dict]`` of endpoints; ``details`` holds the protocol-specific fields
        """
        rows, _ = db.cypher_query(
            _API_ENDPOINTS_IN_PROJECT_QUERY,
            {"project_id": project_id},
            resolve_objects=True,
        )
        result = []
        for endpoint, handler_uid, handler_row, file_path in rows:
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
                    "details": _api_details(endpoint, ApiEndpointNodeModel),
                    "metadata": metadata,
                }
            )
        return sorted(result, key=lambda e: (e["protocol"], e["signature"] or ""))

    def list_api_calls_in_project(self, project_id: int) -> list[dict[str, Any]]:
        """
        List the API calls a project makes in source order.

        Args:
            project_id: ProjectNodeModel's uid

        Returns:
            ``list[dict]`` of calls; ``details`` holds the protocol-specific fields
        """
        rows, _ = db.cypher_query(
            _API_CALLS_IN_PROJECT_QUERY,
            {"project_id": project_id},
            resolve_objects=True,
        )
        result = []
        for call, call_uid, call_row, file_path in rows:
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
                    "details": _api_details(call, ApiCallNodeModel),
                    "metadata": metadata,
                }
            )
        return result


def _api_details(node: ApiNodeModel, role: type[ApiNodeModel]) -> dict[str, Any]:
    """Protocol-specific properties: those the concrete class adds to its role class
    (``RestEndpointNodeModel`` -> ``http_method``, ``path``, ``path_params``), so a new
    protocol model shows up here without touching the API."""

    common = role.defined_properties(rels=False)
    return {name: getattr(node, name) for name in type(node).defined_properties(rels=False) if name not in common}


def _line(row: int | None) -> int | None:
    """0-based UAST row -> 1-based line."""

    return row + 1 if row is not None else None
