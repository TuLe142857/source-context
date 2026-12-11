"""API map handlers of the JavaScript family (javascript, typescript, tsx)."""

from functools import lru_cache

from .rest_api import JavascriptRestApiHandler


@lru_cache
def get_rest_handler() -> JavascriptRestApiHandler:
    """One instance for the family: every spec of it returns this handler."""

    return JavascriptRestApiHandler()
