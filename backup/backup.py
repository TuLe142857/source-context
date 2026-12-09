#!/usr/bin/env python3
"""Back up & restore the data of infrastructure services run by docker compose.

Cross platform (only needs Docker + Python 3.10+), no external libraries:
    - Every container operation is a ``docker compose ...`` command (through the ``Compose`` class).
    - Qdrant's REST API is called with ``urllib`` (standard library).

Flow per service (``dc`` = ``docker compose -f ... --env-file ... --profile ...``):

    postgres (online)
        backup : dc exec postgres pg_dump -Fc -f /tmp/postgres.dump
                 dc cp postgres:/tmp/postgres.dump <backup>/postgres.dump
        restore: dc cp <backup>/postgres.dump postgres:/tmp/postgres.dump
                 dc exec postgres pg_restore --clean --if-exists /tmp/postgres.dump

    redis (online backup, restore needs a stop)
        backup : dc exec redis redis-cli SAVE
                 dc cp redis:/data/dump.rdb <backup>/redis.rdb
        restore: dc stop redis
                 dc cp <backup>/redis.rdb redis:/data/dump.rdb
                 dc start redis

    neo4j (Community Edition can only dump an offline database)
        backup : dc stop neo4j
                 dc run --rm neo4j neo4j-admin database dump neo4j --to-path=/data
                 dc cp neo4j:/data/neo4j.dump <backup>/neo4j.dump
                 dc start neo4j
        restore: dc stop neo4j
                 dc cp <backup>/neo4j.dump neo4j:/data/neo4j.dump
                 dc run --rm neo4j neo4j-admin database load neo4j --from-path=/data
                 dc start neo4j

    qdrant (online, every collection)
        backup : GET  /collections
                 POST /collections/<c>/snapshots          -> creates a snapshot inside the container
                 dc cp qdrant:/qdrant/snapshots/<c>/<snapshot> <backup>/qdrant/<c>.snapshot
                 DELETE /collections/<c>/snapshots/<snapshot>
        restore: dc cp <backup>/qdrant/<c>.snapshot qdrant:/qdrant/snapshots/<c>/restore.snapshot
                 PUT  /collections/<c>/snapshots/recover  (location=file:///qdrant/snapshots/...)

    rustfs / S3 (copies the whole /data volume while the service is stopped)
        backup : dc stop rustfs
                 dc cp rustfs:/data - > <backup>/rustfs.tar
                 dc start rustfs
        restore: dc stop rustfs
                 dc run --rm rustfs sh -c "find /data -mindepth 1 -delete"
                 dc cp -a - rustfs:/ < <backup>/rustfs.tar
                 dc start rustfs

Backup result: a ``backup_YYYYmmdd_HHMMSS`` folder with the files above and ``meta.json``.

Examples (run from the project root):
    python backup/backup.py backup --env-file .env.dev -f docker-compose.yml -f docker-compose.dev.yml
    python backup/backup.py backup --env-file .env.prod -f docker-compose.yml -f docker-compose.prod.yml \\
        --profile infra -s postgres redis
    python backup/backup.py restore backup/backup_20261206_150000 -s neo4j

Restore reads the compose files, env files, profiles and project name from the backup's ``meta.json``,
so it always targets the same compose setup the backup was taken from.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import IO, Any

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent


# ==================================================================================================
#   docker compose
# ==================================================================================================
class Compose:
    """Alias of ``docker compose`` for one project (compose files, env files, profiles).

    Every command is printed before it runs, so the flow is easy to trace.
    """

    def __init__(
        self,
        compose_files: list[str],
        env_files: list[str],
        profiles: list[str],
        project_name: str | None = None,
    ):
        self.compose_files = compose_files
        self.env_files = env_files
        self.profiles = profiles
        self.base_cmd = ["docker", "compose"]
        for file in compose_files:
            self.base_cmd += ["-f", file]
        for env_file in env_files:
            self.base_cmd += ["--env-file", env_file]
        for profile in profiles:
            self.base_cmd += ["--profile", profile]
        if project_name:
            self.base_cmd += ["-p", project_name]
        self._config: dict[str, Any] | None = None

    def _call(
        self,
        args: list[str],
        stdin: IO[bytes] | None = None,
        stdout: IO[bytes] | None = None,
        env: dict[str, str] | None = None,
        quiet: bool = False,
    ) -> str:
        """Run ``docker compose <args>`` and return stdout (unless it is written to ``stdout``)."""
        if not quiet:
            print("    $ docker compose " + " ".join(args))
        result = subprocess.run(
            self.base_cmd + args,
            stdin=stdin if stdin is not None else subprocess.DEVNULL,
            stdout=stdout if stdout is not None else subprocess.PIPE,
            stderr=subprocess.PIPE,
            env={**os.environ, **env} if env else None,
        )
        if result.returncode != 0:
            error = result.stderr.decode(errors="replace").strip()
            raise RuntimeError(f"docker compose {args[0]} failed (exit {result.returncode}): {error}")
        return "" if stdout is not None else result.stdout.decode(errors="replace")

    def config(self) -> dict[str, Any]:
        """Resolved compose configuration (``docker compose config --format json``)."""
        if self._config is None:
            self._config = json.loads(self._call(["config", "--format", "json"], quiet=True))
        return self._config

    def project_name(self) -> str:
        return str(self.config()["name"])

    def read_env(self, service: str, key: str) -> str:
        """Read an environment variable configured for a compose service."""
        environment = self.config()["services"][service].get("environment") or {}
        return str(environment.get(key) or "")

    def stop(self, service: str) -> None:
        self._call(["stop", service])

    def start(self, service: str) -> None:
        self._call(["start", service])

    def exec(self, service: str, cmd: list[str], env: dict[str, str] | None = None) -> str:
        """``docker compose exec`` into a running container.

        ``env`` is passed as ``-e KEY`` (the value comes from this process's environment), so
        secrets never show up in the printed command line.
        """
        env_args = []
        for key in env or {}:
            env_args += ["-e", key]
        return self._call(["exec", "-T", *env_args, service, *cmd], env=env)

    def run(self, service: str, cmd: list[str], entrypoint: str | None = None) -> str:
        """Run a throwaway container (``docker compose run --rm``) with the service's image and volumes."""
        entrypoint_args = ["--entrypoint", entrypoint] if entrypoint else []
        return self._call(["run", "--rm", "-T", "--no-deps", *entrypoint_args, service, *cmd])

    def copy(
        self,
        source: str,
        target: str,
        archive: bool = False,
        stdin: IO[bytes] | None = None,
        stdout: IO[bytes] | None = None,
    ) -> None:
        """Copy files between a container and the host (``service:/path`` <-> host path).

        Use ``-`` as source/target to read/write a tar stream via stdin/stdout. ``archive=True`` keeps uid/gid.
        """
        options = ["-a"] if archive else []
        self._call(["cp", *options, source, target], stdin=stdin, stdout=stdout)

    def port(self, service: str, container_port: int) -> str:
        """The ``host:port`` address published on the host for a service port."""
        address = self._call(["port", service, str(container_port)], quiet=True).strip()
        return address.replace("0.0.0.0", "127.0.0.1")


# ==================================================================================================
#   Postgres
# ==================================================================================================
def backup_postgres(compose: Compose, out_dir: Path) -> list[Path]:
    user = compose.read_env("postgres", "POSTGRES_USER")
    db = compose.read_env("postgres", "POSTGRES_DB")
    compose.exec("postgres", ["pg_dump", "-U", user, "-d", db, "-Fc", "-f", "/tmp/postgres.dump"])
    compose.copy("postgres:/tmp/postgres.dump", str(out_dir / "postgres.dump"))
    compose.exec("postgres", ["rm", "-f", "/tmp/postgres.dump"])
    return [out_dir / "postgres.dump"]


def restore_postgres(compose: Compose, backup_dir: Path) -> None:
    user = compose.read_env("postgres", "POSTGRES_USER")
    db = compose.read_env("postgres", "POSTGRES_DB")
    compose.copy(str(backup_dir / "postgres.dump"), "postgres:/tmp/postgres.dump")
    try:
        compose.exec(
            "postgres",
            ["pg_restore", "--clean", "--if-exists", "--no-owner", "-U", user, "-d", db, "/tmp/postgres.dump"],
        )
    finally:
        compose.exec("postgres", ["rm", "-f", "/tmp/postgres.dump"])


# ==================================================================================================
#   Redis
# ==================================================================================================
def redis_cli(compose: Compose, *args: str) -> str:
    # The redis service has no environment variable holding the user/password (they are set in
    # its `command`), so read them from the backend configuration instead.
    user = compose.read_env("backend", "SOURCE_CONTEXT_REDIS_USER")
    password = compose.read_env("backend", "SOURCE_CONTEXT_REDIS_PASSWORD")
    command = ["redis-cli", "--no-auth-warning", "--user", user, *args]
    return compose.exec("redis", command, env={"REDISCLI_AUTH": password})


def backup_redis(compose: Compose, out_dir: Path) -> list[Path]:
    redis_cli(compose, "SAVE")
    compose.copy("redis:/data/dump.rdb", str(out_dir / "redis.rdb"))
    return [out_dir / "redis.rdb"]


def restore_redis(compose: Compose, backup_dir: Path) -> None:
    # Stop first: Redis runs SAVE on shutdown and would overwrite the file copied in.
    compose.stop("redis")
    try:
        compose.copy(str(backup_dir / "redis.rdb"), "redis:/data/dump.rdb")
    finally:
        compose.start("redis")


# ==================================================================================================
#   Neo4j
# ==================================================================================================
def backup_neo4j(compose: Compose, out_dir: Path) -> list[Path]:
    # The dump is written to the /data volume so `cp` can fetch it (the `run --rm` container is gone).
    compose.stop("neo4j")
    try:
        compose.run(
            "neo4j",
            ["neo4j-admin", "database", "dump", "neo4j", "--to-path=/data", "--overwrite-destination=true"],
        )
        compose.copy("neo4j:/data/neo4j.dump", str(out_dir / "neo4j.dump"))
    finally:
        compose.start("neo4j")
    compose.exec("neo4j", ["rm", "-f", "/data/neo4j.dump"])
    return [out_dir / "neo4j.dump"]


def restore_neo4j(compose: Compose, backup_dir: Path) -> None:
    compose.stop("neo4j")
    try:
        compose.copy(str(backup_dir / "neo4j.dump"), "neo4j:/data/neo4j.dump")
        compose.run(
            "neo4j",
            ["neo4j-admin", "database", "load", "neo4j", "--from-path=/data", "--overwrite-destination=true"],
        )
    finally:
        compose.start("neo4j")
    compose.exec("neo4j", ["rm", "-f", "/data/neo4j.dump"])


# ==================================================================================================
#   Qdrant
# ==================================================================================================
def qdrant_api(compose: Compose, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
    """Call Qdrant's REST API through the port published on the host and return the ``result`` field."""
    url = f"http://{compose.port('qdrant', 6333)}{path}"
    print(f"    > {method} {url}")
    request = urllib.request.Request(url, method=method)
    request.add_header("api-key", compose.read_env("qdrant", "QDRANT__SERVICE__API_KEY"))
    data = None
    if body is not None:
        request.add_header("Content-Type", "application/json")
        data = json.dumps(body).encode()
    with urllib.request.urlopen(request, data=data, timeout=3600) as response:
        return json.loads(response.read())["result"]


def backup_qdrant(compose: Compose, out_dir: Path) -> list[Path]:
    (out_dir / "qdrant").mkdir()
    files = []
    for collection in qdrant_api(compose, "GET", "/collections")["collections"]:
        name = collection["name"]
        snapshot = qdrant_api(compose, "POST", f"/collections/{name}/snapshots")["name"]
        try:
            compose.copy(f"qdrant:/qdrant/snapshots/{name}/{snapshot}", str(out_dir / "qdrant" / f"{name}.snapshot"))
        finally:
            # Delete the snapshot inside the container so it does not take up Qdrant's disk.
            qdrant_api(compose, "DELETE", f"/collections/{name}/snapshots/{snapshot}")
        files.append(out_dir / "qdrant" / f"{name}.snapshot")
    return files


def restore_qdrant(compose: Compose, backup_dir: Path) -> None:
    # Each <collection>.snapshot file overwrites the collection with the same name.
    for snapshot_file in sorted((backup_dir / "qdrant").glob("*.snapshot")):
        name = snapshot_file.stem
        container_path = f"/qdrant/snapshots/{name}/restore.snapshot"
        compose.exec("qdrant", ["mkdir", "-p", f"/qdrant/snapshots/{name}"])
        compose.copy(str(snapshot_file), f"qdrant:{container_path}")
        try:
            qdrant_api(
                compose,
                "PUT",
                f"/collections/{name}/snapshots/recover",
                {"location": f"file://{container_path}", "priority": "snapshot"},
            )
        finally:
            compose.exec("qdrant", ["rm", "-f", container_path])


# ==================================================================================================
#   RustFS (S3)
# ==================================================================================================
def backup_rustfs(compose: Compose, out_dir: Path) -> list[Path]:
    compose.stop("rustfs")
    try:
        with open(out_dir / "rustfs.tar", "wb") as tar_file:
            compose.copy("rustfs:/data", "-", stdout=tar_file)
    finally:
        compose.start("rustfs")
    return [out_dir / "rustfs.tar"]


def restore_rustfs(compose: Compose, backup_dir: Path) -> None:
    compose.stop("rustfs")
    try:
        compose.run("rustfs", ["-c", "find /data -mindepth 1 -delete"], entrypoint="sh")
        # The tar holds a `data/` folder with the original uid/gid (-a), so extract it into `/`.
        with open(backup_dir / "rustfs.tar", "rb") as tar_file:
            compose.copy("-", "rustfs:/", archive=True, stdin=tar_file)
    finally:
        compose.start("rustfs")


# ==================================================================================================
#   Backup / Restore
# ==================================================================================================
# Compose service name -> (backup function, restore function)
SERVICES = {
    "postgres": (backup_postgres, restore_postgres),
    "redis": (backup_redis, restore_redis),
    "neo4j": (backup_neo4j, restore_neo4j),
    "qdrant": (backup_qdrant, restore_qdrant),
    "rustfs": (backup_rustfs, restore_rustfs),
}


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        for chunk in iter(lambda: file.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def project_path(path: str) -> str:
    """Path relative to the project root when it is inside it, otherwise the absolute path."""
    try:
        return Path(path).relative_to(PROJECT_DIR).as_posix()
    except ValueError:
        return path


def select_services(compose: Compose, requested: list[str]) -> list[str]:
    """Keep the requested services that exist in the compose configuration."""
    available = compose.config()["services"]
    skipped = [service for service in requested if service not in available]
    if skipped:
        print(f"Not in the compose configuration, skipped: {', '.join(skipped)}", file=sys.stderr)
    return [service for service in requested if service in available]


def backup(compose: Compose, services: list[str], output_root: Path) -> int:
    """Back up each service into ``backup_<timestamp>/`` and write ``meta.json`` last."""
    started = datetime.now()
    out_dir = output_root / f"backup_{started:%Y%m%d_%H%M%S}"
    out_dir.mkdir(parents=True)
    print(f"Backup folder: {out_dir}")

    done: dict[str, dict[str, str]] = {}  # {"postgres": {"postgres.dump": "<sha256>"}, ...}
    failed: dict[str, str] = {}
    for service in services:
        print(f"\n==> backup {service}")
        backup_func, _ = SERVICES[service]
        try:
            files = backup_func(compose, out_dir)
            done[service] = {file.relative_to(out_dir).as_posix(): sha256_of(file) for file in files}
            print("    OK: " + ", ".join(done[service]))
        except Exception as error:
            failed[service] = str(error)
            print(f"    ERROR: {error}", file=sys.stderr)

    meta = {
        "created_at": started.isoformat(timespec="seconds"),
        "composes": [project_path(file) for file in compose.compose_files],
        "env_files": [project_path(file) for file in compose.env_files],
        "profiles": compose.profiles,
        "project_name": compose.project_name(),
        "services": done,
        "failed": failed,
    }
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nDone: {len(done)} succeeded, {len(failed)} failed -> {out_dir / 'meta.json'}")
    return 1 if failed else 0


def restore(backup_dir: Path, services: list[str], yes: bool) -> int:
    """Verify checksums, then restore each service recorded in ``meta.json``.

    The ``Compose`` setup (files, env files, profiles, project name) comes from ``meta.json``.
    """
    meta = json.loads((backup_dir / "meta.json").read_text(encoding="utf-8"))
    compose = Compose(
        # Paths in meta.json are relative to the project root (or absolute when outside it).
        compose_files=[str(PROJECT_DIR / file) for file in meta["composes"]],
        env_files=[str(PROJECT_DIR / file) for file in meta["env_files"]],
        profiles=meta["profiles"],
        project_name=meta["project_name"],
    )
    missing = [service for service in services if service not in meta["services"]]
    if missing:
        print(f"Not in the backup, skipped: {', '.join(missing)}", file=sys.stderr)
    services = select_services(compose, [service for service in services if service in meta["services"]])

    print(f"Source : {backup_dir} (created {meta['created_at']})")
    print(f"Compose: project {meta['project_name']}, files {meta['composes']}, env files {meta['env_files']}")
    print(f"This will OVERWRITE the current data of: {', '.join(services)}")
    if not yes and input("Type 'yes' to continue: ").strip() != "yes":
        print("Cancelled.")
        return 1

    failed: dict[str, str] = {}
    for service in services:
        print(f"\n==> restore {service}")
        _, restore_func = SERVICES[service]
        try:
            for name, checksum in meta["services"][service].items():
                if sha256_of(backup_dir / name) != checksum:
                    raise RuntimeError(f"Checksum mismatch, the file may be corrupted: {name}")
            restore_func(compose, backup_dir)
            print("    OK")
        except Exception as error:
            failed[service] = str(error)
            print(f"    ERROR: {error}", file=sys.stderr)

    print(f"\nDone: {len(services) - len(failed)} succeeded, {len(failed)} failed.")
    return 1 if failed else 0


# ==================================================================================================
#   CLI
# ==================================================================================================
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Back up & restore infrastructure services run by docker compose.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    backup_parser = subparsers.add_parser("backup", help="Back up services")
    backup_parser.add_argument(
        "-o", "--output", type=Path, default=SCRIPT_DIR, help="Folder holding backup_* (default: the script folder)"
    )

    restore_parser = subparsers.add_parser("restore", help="Restore from a backup_* folder")
    restore_parser.add_argument("backup_dir", type=Path, help="The backup_* folder to restore")
    restore_parser.add_argument("-y", "--yes", action="store_true", help="Do not ask for confirmation")

    # Only backup takes the compose setup; restore reads it from meta.json.
    backup_parser.add_argument("-f", "--file", dest="files", action="append", help="Compose file, repeatable")
    backup_parser.add_argument("--env-file", dest="env_files", action="append", default=[], help="Env file, repeatable")
    backup_parser.add_argument("--profile", dest="profiles", action="append", default=[], help="Profile, repeatable")
    backup_parser.add_argument("-p", "--project-name", help="Compose project name")

    for sub in (backup_parser, restore_parser):
        sub.add_argument(
            "-s", "--services", nargs="+", choices=list(SERVICES), default=list(SERVICES), help="Default: all"
        )
    return parser.parse_args()


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", line_buffering=True)  # print non-ASCII correctly on Windows
    args = parse_args()
    try:
        if args.command == "restore":
            return restore(args.backup_dir.resolve(), args.services, args.yes)

        # Use absolute paths so the script works from any folder.
        files = [str(Path(file).resolve()) for file in args.files or [PROJECT_DIR / "docker-compose.yml"]]
        env_files = [str(Path(file).resolve()) for file in args.env_files]
        compose = Compose(files, env_files, args.profiles, args.project_name)
        return backup(compose, select_services(compose, args.services), args.output.resolve())
    except (RuntimeError, OSError, KeyError) as error:
        print(f"Error: {error!r}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
