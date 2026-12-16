"""JavaScript and JSX language capabilities."""

from app.domain.source_file import SOURCE_LANGUAGE_EXTENSIONS, SourceLanguage
from app.engine.languages.ecmascript.api_map import ECMASCRIPT_REST
from app.engine.languages.ecmascript.scip import ECMASCRIPT_SCIP
from app.engine.registry import LanguageSpec, ParserSpec

from .parser.adapter import get_adapter, get_language

JAVASCRIPT = LanguageSpec(
    language=SourceLanguage.JAVASCRIPT,
    variants=(
        ParserSpec(
            name=SourceLanguage.JAVASCRIPT,
            extensions=SOURCE_LANGUAGE_EXTENSIONS[SourceLanguage.JAVASCRIPT],
            language_factory=get_language,
            adapter_factory=get_adapter,
        ),
    ),
    scip=ECMASCRIPT_SCIP,
    detectors=(ECMASCRIPT_REST,),
)
