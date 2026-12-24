"""SCIP configuration shared by JavaScript and TypeScript projects."""

import shlex

from app.engine.scip.indexer.sandbox import SCIPSandbox


def scip_typescript_command(project_path: str, output_path: str) -> str:
    """scip-typescript, for JavaScript and TypeScript projects alike.

    If a tsconfig.json or jsconfig.json exists, index directly in place so that
    relative `extends` paths (e.g. monorepo configs like `../../.configs/tsconfig.base.json`)
    resolve correctly against parent folders.
    If no config exists, copy to a writable working directory so `--infer-tsconfig`
    can generate a tsconfig.json on the read-only volume.
    """

    work = "/tmp/scip-project"
    quoted_proj = shlex.quote(project_path)
    quoted_out = shlex.quote(output_path)
    quoted_work = shlex.quote(work)
    quoted_tsconfig = shlex.quote(f"{project_path}/tsconfig.json")
    quoted_jsconfig = shlex.quote(f"{project_path}/jsconfig.json")

    script = (
        f"if [ -f {quoted_tsconfig} ] || [ -f {quoted_jsconfig} ]; then "
        f"cd {quoted_proj} && scip-typescript index --output {quoted_out}; "
        f"else "
        f"cp -a {quoted_proj} {quoted_work} && cd {quoted_work} && "
        f"scip-typescript index --infer-tsconfig --output {quoted_out}; "
        f"fi"
    )
    return f"sh -c {shlex.quote(script)}"


ECMASCRIPT_SCIP = SCIPSandbox(
    image_tags=("ghcr.io/tule142857/source-context/sandbox/node24:latest",),
    command_builder=scip_typescript_command,
)
