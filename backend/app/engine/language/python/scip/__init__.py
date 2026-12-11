"""SCIP indexer of Python: scip-python, one image per Python version."""

from app.engine.scip.indexer.sandbox import SCIPSandbox


def make_sandbox() -> SCIPSandbox:
    """Build the Python sandbox; this checks its Docker images."""

    return SCIPSandbox(
        language="python",
        image_tags=[
            "sandbox/python310:latest",
            "sandbox/python311:latest",
            "sandbox/python312:latest",
            "sandbox/python313:latest",
            "sandbox/python314:latest",
        ],
        command_builder=lambda project_path, output_path: (
            f"scip-python index --output {output_path}"
        ),
    )
