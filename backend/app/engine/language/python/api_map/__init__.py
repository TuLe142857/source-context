"""API map handlers of Python."""

from functools import lru_cache

from .rest_api import PythonRestApiHandler


@lru_cache
def get_rest_handler() -> PythonRestApiHandler:
    return PythonRestApiHandler()
