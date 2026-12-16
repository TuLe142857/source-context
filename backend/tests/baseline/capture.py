"""Capture real SCIP outputs from read-only temporary checkouts."""

import tempfile
import time
from pathlib import Path

from app.engine.languages import get_language_registry
from app.engine.scip.indexer.sandbox import get_docker_client
from app.engine.scip.proto import scip_pb2 as scip

from .sample import checkout


def capture(root: Path, folder: str, language: str, target: Path) -> None:
    """Measure an isolated indexer and compare documents with the recorded protobuf."""
    sandbox = get_language_registry().get_sandbox(language)
    assert sandbox
    output = "/sandbox/output/index.scip"
    project = "/sandbox/projects/" + folder
    start = time.perf_counter()
    container = get_docker_client().containers.run(
        sandbox.image_tags[0],
        sandbox.command_builder(project, output),
        volumes={str(root / folder): {"bind": project, "mode": "ro"}},
        working_dir=project,
        network_disabled=True,
        detach=True,
    )
    try:
        peak = 0
        while container.status != "exited" and time.perf_counter() - start < 90:
            usage = container.stats(stream=False, one_shot=True)["memory_stats"]
            peak = max(peak, usage.get("usage", 0))
            time.sleep(0.05)
            container.reload()
        assert container.wait(timeout=5)["StatusCode"] == 0, container.logs()
        data = sandbox.read_file_in_container(container, output)
        assert data
        print(target.name, len(data), round(time.perf_counter() - start, 3), peak)
        recorded = scip.Index.FromString(target.read_bytes())
        fresh = scip.Index.FromString(data)
        assert sorted(fresh.documents, key=lambda d: d.relative_path) == sorted(
            recorded.documents, key=lambda d: d.relative_path
        ), target
    finally:
        container.remove(force=True, v=True)


if __name__ == "__main__":
    dest = Path(__file__).parent / "fixtures"
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        print(checkout(root, False))
        capture(root, "server", "python", dest / "server.scip")
        capture(root, "web", "typescript", dest / "web.scip")
        print(checkout(root, True))
        capture(root, "server", "python", dest / "changed.scip")
