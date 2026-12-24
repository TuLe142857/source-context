"""Run a selected SCIP indexer in a Docker sandbox."""

from __future__ import annotations

import tarfile
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from tempfile import TemporaryFile
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from docker import DockerClient  # type: ignore[attr-defined]
    from docker.models.containers import Container  # type: ignore[import-not-found]


@lru_cache
def get_docker_client() -> DockerClient:
    """Docker Client singleton"""
    import docker

    return docker.from_env()  # type: ignore[attr-defined]


@dataclass(frozen=True, kw_only=True)
class SCIPSandbox:
    """Immutable indexer command and allowed image tags, default first."""

    command_builder: Callable[[str, str], str]
    """
    Callable (project_path, output_path) -> command.
    Use to generate command to run in docker container
    """

    image_tags: tuple[str, ...]
    """Docker image tags"""

    @staticmethod
    def read_file_in_container(container: Container, file_path: str) -> bytes | None:
        """Read a generated index from a container archive."""
        chunks, _ = container.get_archive(file_path)
        with TemporaryFile() as archive:
            for chunk in chunks:
                archive.write(chunk)
            archive.seek(0)
            with tarfile.open(fileobj=archive) as tar:
                member = tar.next()
                if member is None:
                    return None
                stream = tar.extractfile(member)
                if stream is None:
                    return None
                with stream:
                    return stream.read()

    def index(self, project_path: str, image_tag: str | None = None) -> bytes:
        """
        Run SCIP indexing for a project inside a Docker container.

        This method follows the Docker-out-of-Docker (DooD) pattern:
            - The process calling this method is itself running inside a
              Docker container (e.g. a backend or worker container).
            - That container has the host machine's Docker socket mounted,
              allowing it to control containers on the host's Docker daemon
              via the Docker Python SDK.
            - The container also has a named volume mounted, pointing to
              where repositories are stored on the host.
            - The name of this named volume corresponds to
              ``settings.repository_workspace_root``.

        Args:
            project_path: Path to the project, relative to
                ``settings.repository_workspace_root``.
            image_tag: Tag of the Docker image to use for indexing. If
                ``None``, the first tag in ``self.image_tags`` is used.

        Returns:
            bytes: Contents of the generated SCIP index file (``index.scip``).

        Raises:
            ValueError: If ``image_tag`` is provided but is not found in
                ``self.image_tags``.
            RuntimeError: If the indexing container exits with a non-zero
                status code, or if the generated index file cannot be read
                from the container.

        Example:
            Given:
                - ``settings.repository_workspace_root`` = "/repository-workspaces"
                - The repository is stored at "/repository-workspaces/repo_name"
                - The repository contains a project "backend/"

            Then ``project_path`` should be "repo_name/backend".
        """
        from docker.errors import ImageNotFound  # type: ignore[import-not-found]
        from docker.types import Mount  # type: ignore[import-not-found]

        if image_tag is None:
            image_tag = self.image_tags[0]
        elif image_tag not in self.image_tags:
            raise ValueError(f"Unsupported SCIP image: '{image_tag}'")

        docker_client = get_docker_client()
        try:
            docker_client.images.get(image_tag)
        except ImageNotFound as exc:
            raise ValueError(f"SCIP image not found locally. Run 'docker pull {image_tag}'") from exc
        container = None

        try:
            mounts = [
                Mount(
                    target="/sandbox/projects/",
                    source="workspace_repo",
                    type="volume",
                    read_only=True,
                )
            ]

            command = self.command_builder(f"/sandbox/projects/{project_path}", "/sandbox/output/index.scip")

            container = docker_client.containers.run(
                image=image_tag,
                command=command,
                mounts=mounts,
                detach=True,
                working_dir=f"/sandbox/projects/{project_path}",
            )

            result = container.wait()
            status_code = result.get("StatusCode", -1)
            if status_code != 0:
                raise RuntimeError(f"Container run failed. Command={command} Logs={container.logs()}")

            index_bytes = self.read_file_in_container(container, "/sandbox/output/index.scip")
            if index_bytes is None:
                raise RuntimeError("indexing error")
            return index_bytes
        finally:
            if container is not None:
                container.remove(force=True, v=True)
