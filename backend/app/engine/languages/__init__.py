"""Compose the language registry used by indexing and API detection."""

from functools import cache

from app.engine.registry import LanguageRegistry

from .javascript import JAVASCRIPT
from .python import PYTHON
from .typescript import TYPESCRIPT


@cache
def get_language_registry() -> LanguageRegistry:
    """Return the process-wide registry of immutable language specifications."""
    return LanguageRegistry((PYTHON, JAVASCRIPT, TYPESCRIPT))
