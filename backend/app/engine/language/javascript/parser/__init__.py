"""JavaScript parser: tree-sitter grammar and UAST converter."""

from functools import lru_cache

from app.engine.parser.uast import BaseUASTConverter, UASTConverter

from .adapter import get_adapter, get_language


@lru_cache
def get_converter() -> UASTConverter:
    """Return the cached JavaScript UAST converter."""

    return BaseUASTConverter(get_adapter())


__all__ = ["get_converter", "get_language"]
