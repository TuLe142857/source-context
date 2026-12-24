"""Regression tests for language registration and lazy capability selection."""

import subprocess
import sys
from dataclasses import replace
from unittest.mock import Mock, patch

import pytest

from app.domain.source_file import SOURCE_LANGUAGE_BY_EXTENSION, SourceLanguage
from app.engine.languages import get_language_registry
from app.engine.languages.javascript import JAVASCRIPT
from app.engine.languages.python import PYTHON
from app.engine.languages.typescript import TYPESCRIPT
from app.engine.parser import UnsupportedLanguageError
from app.engine.registry import DetectorSpec, LanguageRegistry, LanguageSpec
from app.engine.scip.indexer.sandbox import SCIPSandbox


@pytest.mark.parametrize(("extension", "language"), SOURCE_LANGUAGE_BY_EXTENSION.items())
def test_file_resolution(extension: str, language: SourceLanguage) -> None:
    """Resolve every public extension, including mixed-case paths and JSX grammars."""
    registry = get_language_registry()
    filename = f"src.v1/View{extension.upper()}"
    spec, variant = registry.resolve_file(filename)
    assert spec.language is language
    assert variant.name == ("tsx" if extension == ".tsx" else language.value)
    source = b"value = 1" if language == SourceLanguage.PYTHON else b"const value = 1;"
    if extension in (".jsx", ".tsx"):
        source = b"export function View() { return <div />; }"
    tree = variant.parser().parse(source)
    assert not tree.root_node.has_error
    root = variant.converter().convert(tree, source, filename)
    assert root.children


def test_parser_only() -> None:
    """A grammar can run on its own with optional capabilities absent."""
    spec = LanguageSpec(language=SourceLanguage.PYTHON, variants=PYTHON.variants)
    registry = LanguageRegistry((spec,))
    assert registry.resolve_file("stub.pyi")[0] is spec
    assert registry.get_sandbox("python") is None
    assert registry.get_sandbox("unknown") is None
    assert list(registry.detectors_for_files(["stub.pyi", "README"])) == []
    with pytest.raises(UnsupportedLanguageError):
        registry.resolve_file("readme.md")


def test_inconsistent_specs() -> None:
    """Reject conflicting names, incomplete extension coverage and duplicate rules."""
    with pytest.raises(ValueError, match="Duplicate language"):
        LanguageRegistry((PYTHON, PYTHON))
    duplicate = replace(PYTHON.variants[0], extensions=(".py", ".PY"))
    with pytest.raises(ValueError, match="Duplicate extension"):
        LanguageRegistry([replace(PYTHON, variants=(duplicate,))])
    incomplete = replace(PYTHON.variants[0], extensions=(".py",))
    with pytest.raises(ValueError, match="Extension mismatch"):
        LanguageRegistry([replace(PYTHON, variants=(incomplete,))])
    collision = replace(JAVASCRIPT.variants[0], name="PYTHON")
    with pytest.raises(ValueError, match="Duplicate parser variant"):
        LanguageRegistry([PYTHON, replace(JAVASCRIPT, variants=(collision,))])
    detector = DetectorSpec("python.rest", Mock())
    with pytest.raises(ValueError, match="Conflicting detector"):
        LanguageRegistry([PYTHON, replace(JAVASCRIPT, detectors=(detector,))])


def test_pattern_conflicts() -> None:
    """Detect identical patterns at registration and overlapping ones at lookup."""
    py = replace(PYTHON.variants[0], filename_patterns=("tool*",))
    js = replace(JAVASCRIPT.variants[0], filename_patterns=("TOOL*",))
    python = replace(PYTHON, variants=(py,))
    with pytest.raises(ValueError, match="Duplicate filename pattern"):
        LanguageRegistry((python, replace(JAVASCRIPT, variants=(js,))))
    js = replace(js, filename_patterns=("*script",))
    registry = LanguageRegistry((python, replace(JAVASCRIPT, variants=(js,))))
    assert registry.resolve_file("bin/TOOL")[0] is python
    with pytest.raises(ValueError, match="Ambiguous"):
        registry.resolve_file("bin/ToolScript")


def test_shared_capabilities() -> None:
    """Group all JS/TS files in a single detector run with project-local state."""
    registry = get_language_registry()
    assert registry.get_sandbox("typescript") is registry.get_sandbox("javascript") is not None
    assert registry.get_sandbox("tsx") is None
    assert JAVASCRIPT.detectors == TYPESCRIPT.detectors
    factory = Mock(side_effect=Mock)
    detector = DetectorSpec("test.rest", factory)
    shared = LanguageRegistry(tuple(replace(spec, detectors=(detector,)) for spec in (JAVASCRIPT, TYPESCRIPT)))
    files = ["app.ts", "view.tsx", "router.js"]
    [(handler, paths)] = shared.detectors_for_files([*files, "extra.txt"])
    assert paths == sorted(files)
    factory.assert_called_once_with()
    [(other, _)] = shared.detectors_for_files(["next.js"])
    assert handler is not other


def test_parse_in_isolation() -> None:
    """Import and parse in a fresh process without application settings or clients."""
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys
from app.engine.languages import get_language_registry
registry = get_language_registry()
for filename in ("a.py","a.js","a.ts","a.tsx"):
    _, variant = registry.resolve_file(filename)
    variant.converter().convert(variant.parser().parse(b""), b"", filename)
assert not {"docker","neo4j","qdrant_client","app.core.config"} & sys.modules.keys()
""",
        ],
        env={"ENVIRONMENT": "fixture"},
        check=True,
    )


def test_selected_scip_image() -> None:
    """Validate only the image chosen for the current indexer invocation."""
    image: str = "ghcr.io/tule142857/source-context/sandbox/python313:latest"
    with patch("app.engine.scip.indexer.sandbox.get_docker_client") as client:
        sandbox = get_language_registry().get_sandbox("python")
        assert sandbox is not None
        client.assert_not_called()
        container = client.return_value.containers.run.return_value
        container.wait.return_value = {"StatusCode": 0}
        with patch.object(SCIPSandbox, "read_file_in_container", return_value=b"index"):
            assert sandbox.index("fixture", image) == b"index"
        client.return_value.images.get.assert_called_once_with(image)
        client.return_value.images.pull.assert_not_called()
        client.return_value.images.list.assert_not_called()
        _, kwargs = client.return_value.containers.run.call_args
        assert kwargs["image"] == image
        assert kwargs["command"] == 'scip-python index --project-version "" --output /sandbox/output/index.scip'
        container.remove.assert_called_once_with(force=True, v=True)
