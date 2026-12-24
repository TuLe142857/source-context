"""REST protocol: URL templates, route prefixes and detected API nodes.

Everything here is language independent; detection lives in ``languages/<language>/``.
"""

from __future__ import annotations

import re
from abc import ABC
from typing import TYPE_CHECKING

from app.engine.graph.model import RestCallNodeModel, RestEndpointNodeModel

from .api_handler import API_KIND, ApiHandler, is_test_path

if TYPE_CHECKING:
    from app.engine.api_map.context import ApiMapContext

type Mount = tuple[str, str, str]
"""``(parent key, child key, prefix)``: FastAPI include_router/mount, Flask register_blueprint,
Express app.use... A router graph is the same thing in every framework."""

_SCHEME_HOST = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*://[^/?#]*")
_PLACEHOLDER = re.compile(r"\{[^{}]*\}")
_MULTI = re.compile(r"\{[^{}/]*:path\}|<path:[^>]+>|\[\[?\.\.\.[^\]]+\]\]?|(?<=/)\*\w*")
_ONE = re.compile(r"\$\{[^}]*\}|\{[^{}/]*\}|<[^<>/]+>|(?<=/):[A-Za-z_]\w*\??|\[[^\]/]+\]")
_NAME = re.compile(
    r"\{\$?([A-Za-z_]\w*)[^{}]*\}|<(?:[^:<>]+:)?([A-Za-z_]\w*)>|(?<=/):([A-Za-z_]\w*)"
    r"|\[(?:\.\.\.)?([A-Za-z_]\w*)\]"
)


# ---------------------------------------------------------------------- URL templates


def split_url(url: str | None) -> tuple[str | None, str | None]:
    """``(target_hint, path)`` of a URL template.

    target_hint: scheme+host (``http://users:8000``) or the leading base placeholder (``{CATALOG_URL}``).
    path: the rest without query and fragment; ``None`` when unknown (``{BASE}`` alone).
    """

    if url is None:
        return None, None
    rest, hint = url.strip(), None
    if match := _SCHEME_HOST.match(rest):
        hint, rest = match.group(0), rest[match.end() :]
    elif rest.startswith("{") and (end := rest.find("}")) > 0:
        hint, rest = rest[: end + 1], rest[end + 1 :]
    rest = re.split(r"[?#]", rest, maxsplit=1)[0]
    if not rest:
        return hint, "/" if hint is not None and _SCHEME_HOST.match(hint) else None
    return hint, rest if rest.startswith("/") else "/" + rest


def join_url(base: str | None, url: str | None) -> str | None:
    """httpx semantics: a relative URL is appended to the base path, an absolute one replaces it."""

    if base is None:
        return url
    if url is None:
        return base.rstrip("/") + "/{}"
    if _SCHEME_HOST.match(url):
        return url
    return base.rstrip("/") + "/" + url.lstrip("/") if url else base


def normalize_path(path: str | None) -> tuple[str | None, list[str]]:
    """``(match_key, parameter names)``: ``/api/v1/users/:id/`` -> ``("/api/v1/users/{}", ["id"])``.

    Parameters of every framework syntax become ``{}`` (one segment) or ``{*}`` (several
    segments); duplicate and trailing slashes go; case is kept.
    """

    if path is None:
        return None, []
    names = [next(group for group in groups if group) for groups in _NAME.findall(path)]
    key = _ONE.sub("{}", _MULTI.sub("\x00", path)).replace("\x00", "{*}")
    return "/" + "/".join(segment for segment in key.split("/") if segment), names


def compose_route_paths(router: str, prefixes: dict[str, str], mounts: list[Mount]) -> list[tuple[str, bool]]:
    """Every full prefix of ``router``, one per chain of mounts reaching it from a root.

    Returns ``(prefix, mounted)``; a router no mount reaches yields its own prefix with
    ``mounted=False``. Cycles are cut by tracking the routers on the current chain.
    """

    def chains(key: str, on_chain: frozenset[str]) -> list[str]:
        own = prefixes.get(key, "")
        parents = [(parent, prefix) for parent, child, prefix in mounts if child == key and parent not in on_chain]
        if not parents:
            return [own]
        return [chain + prefix + own for parent, prefix in parents for chain in chains(parent, on_chain | {key})]

    mounted = any(child == router for _, child, _ in mounts)
    return [(prefix, mounted) for prefix in dict.fromkeys(chains(router, frozenset()))]


class RestApiHandler(ApiHandler, ABC):
    """Build REST detections with normalized path metadata."""

    kind: API_KIND = "rest"

    def endpoint_node(
        self,
        ctx: ApiMapContext,
        *,
        method: str,
        path: str,
        framework: str | None,
        raw: str | None,
        file: str,
        handler_name: str | None,
        detector: str,
        rule: str,
        confidence: float,
        **extra: object,
    ) -> RestEndpointNodeModel:
        """Build an unsaved endpoint detection."""

        match_key, params = normalize_path(path)
        return RestEndpointNodeModel(
            project_id=ctx.project_id,
            match_key=match_key,
            signature=f"{method} {path}",
            raw=raw,
            file_node_uid=ctx.file_uids.get(file),
            framework=framework,
            http_method=method,
            path=path,
            path_params=params,
            metadata={
                "detector": detector,
                "rule": rule,
                "confidence": round(confidence, 3),
                "handler": handler_name,
                "in_test": is_test_path(file),
                **extra,
            },
        )

    def call_node(
        self,
        ctx: ApiMapContext,
        *,
        method: str | None,
        url: str | None,
        library: str | None,
        raw: str | None,
        file: str,
        scope: str,
        detector: str,
        rule: str,
        confidence: float,
        **extra: object,
    ) -> RestCallNodeModel:
        """Build an unsaved call detection.

        A path made only of placeholders has no usable match key.
        """

        target_hint, path = split_url(url)
        if path is not None and not _PLACEHOLDER.sub("", path).strip("/"):
            path = None
        match_key, _ = normalize_path(path)
        return RestCallNodeModel(
            project_id=ctx.project_id,
            match_key=match_key,
            signature=f"{method or '?'} {path or url or '?'}",
            raw=raw,
            file_node_uid=ctx.file_uids.get(file),
            library=library,
            is_dynamic=path is None or "{" in path,
            target_hint=target_hint,
            http_method=method,
            path=path,
            metadata={
                "detector": detector,
                "rule": rule,
                "confidence": round(confidence, 3),
                "url": url,
                "scope": scope,
                "in_test": is_test_path(file),
                **extra,
            },
        )
