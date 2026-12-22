"""SCIP configuration for Python projects."""

from app.engine.scip.indexer.sandbox import SCIPSandbox

PYTHON_SCIP = SCIPSandbox(
    image_tags=(
        "sandbox/python310:latest",
        "sandbox/python311:latest",
        "sandbox/python312:latest",
        "sandbox/python313:latest",
        "sandbox/python314:latest",
    ),
    # Default `--project-version` to "" so scip-python falls back to "." instead of crashing on undefined.
    command_builder=lambda project_path, output_path: f'scip-python index --project-version "" --output {output_path}',
)
