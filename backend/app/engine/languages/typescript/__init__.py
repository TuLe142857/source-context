"""TypeScript project capabilities and its two syntax variants."""

from app.domain.source_file import SOURCE_LANGUAGE_EXTENSIONS, SourceLanguage
from app.engine.languages.ecmascript.api_map import ECMASCRIPT_REST
from app.engine.languages.ecmascript.scip import ECMASCRIPT_SCIP
from app.engine.registry import LanguageSpec, ParserSpec

from .parser.adapter import get_tsx_adapter, get_tsx_language, get_typescript_adapter, get_typescript_language

_EXTENSIONS = SOURCE_LANGUAGE_EXTENSIONS[SourceLanguage.TYPESCRIPT]
TYPESCRIPT = LanguageSpec(
    language=SourceLanguage.TYPESCRIPT,
    variants=(
        ParserSpec(
            name=SourceLanguage.TYPESCRIPT,
            extensions=tuple(ext for ext in _EXTENSIONS if ext != ".tsx"),
            language_factory=get_typescript_language,
            adapter_factory=get_typescript_adapter,
        ),
        ParserSpec(
            name="tsx",
            extensions=(".tsx",),
            language_factory=get_tsx_language,
            adapter_factory=get_tsx_adapter,
        ),
    ),
    scip=ECMASCRIPT_SCIP,
    detectors=(ECMASCRIPT_REST,),
)
