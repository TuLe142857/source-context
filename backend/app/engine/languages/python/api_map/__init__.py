"""REST detector for Python source files."""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.engine.registry import DetectorSpec

if TYPE_CHECKING:
    from app.engine.api_map.handlers import ApiHandler


def _rest_handler() -> ApiHandler:
    from .rest_api import PythonRestApiHandler

    return PythonRestApiHandler()


PYTHON_REST = DetectorSpec("python.rest", _rest_handler)
