"""Python language capabilities."""

from app.domain.source_file import SOURCE_LANGUAGE_EXTENSIONS, SourceLanguage
from app.engine.registry import LanguageSpec, ParserSpec

from .api_map import PYTHON_REST
from .parser.adapter import get_adapter, get_language
from .scip import PYTHON_SCIP

PYTHON = LanguageSpec(
    language=SourceLanguage.PYTHON,
    variants=(
        ParserSpec(
            name=SourceLanguage.PYTHON,
            extensions=SOURCE_LANGUAGE_EXTENSIONS[SourceLanguage.PYTHON],
            language_factory=get_language,
            adapter_factory=get_adapter,
        ),
    ),
    scip=PYTHON_SCIP,
    detectors=(PYTHON_REST,),
)
