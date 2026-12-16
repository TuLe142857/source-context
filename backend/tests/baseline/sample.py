"""Two revisions of a small multi-project checkout."""

import subprocess
from pathlib import Path

FILES = {
    "server/pyproject.toml": '[project]\nname = "fixture"\nversion = "1.0.0"\n',
    "server/main.py": """from fastapi import FastAPI
from routes import router

app = FastAPI()
app.include_router(router, prefix="/api")
""",
    "server/routes.py": """from fastapi import APIRouter

router = APIRouter()

def greeting(name: str) -> str:
    return "Chào " + name

@router.get("/users")
def users():
    return greeting("Tú")

@router.get("/old")
def old():
    return 42
""",
    "web/app.ts": """import express from "express";
import { router } from "./routes";
const app = express();
app.use("/v1", router);
app.use("/v2", router);
""",
    "web/routes.js": """import express from "express";
export const router = express.Router();
router.get("/items", (req, res) => res.json([]));
""",
    "web/view.tsx": """export function load() {
    fetch("/api/users");
    fetch("/api/users");
}
export function View() {
    const title = "Chào 🌏"; load();
    return <div>{title}</div>;
}
""",
    "web/tsconfig.json": '{"compilerOptions":{"allowJs":true,"jsx":"preserve","module":"commonjs"}}',
    "web/package.json": '{"name":"fixture","version":"1.0.0"}',
}


def checkout(root: Path, changed: bool, scale: int = 1, padding: int = 0) -> str:
    """Commit a reproducible revision using only local files."""
    files = FILES.copy()
    if padding:
        if scale <= 1 or not 0 <= padding <= 900_000:
            raise ValueError("Use padding up to 900000 bytes with a scaled clean fixture")
        for name in files:
            if name.endswith((".py", ".js", ".ts", ".tsx")):
                files[name] += ("#" if name.endswith(".py") else "//") + "a" * padding + "\n"
    if changed:
        files["server/main.py"] = files["server/main.py"].replace("from routes", "from handlers")
        files["server/handlers.py"] = files.pop("server/routes.py").split('@router.get("/old")')[0]
        (root / "server/routes.py").unlink(missing_ok=True)
    for i in range(scale):
        for name, source in files.items():
            path = root / name
            if i:
                path = path.parent / f"copy{i}" / path.name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(source)

    def git(*args: str) -> str:
        return subprocess.check_output(
            ["git", *args],
            cwd=root,
            text=True,
            env={
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_CONFIG_GLOBAL": "/dev/null",
                "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z",
                "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z",
                "GIT_AUTHOR_NAME": "Fixture",
                "GIT_COMMITTER_NAME": "Fixture",
                "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
                "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
            },
        ).strip()

    git("init", "-q")
    git("add", "server", "web")
    git("commit", "-qm", "rename" if changed else "initial")
    return git("rev-parse", "HEAD")
