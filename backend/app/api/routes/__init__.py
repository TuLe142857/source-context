from fastapi import APIRouter

from app.api.routes.auth import router as auth_router
from app.api.routes.github import router as github_router
from app.api.routes.indexing import router as indexing_router
from app.api.routes.pats import router as pats_router
from app.api.routes.projects import router as projects_router
from app.api.routes.repo_profiles import router as repo_profiles_router
from app.api.routes.repositories import router as repositories_router
from app.api.routes.webhooks import router as webhooks_router
from app.api.routes.workspaces import router as workspaces_router

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(auth_router)
api_router.include_router(pats_router)
api_router.include_router(workspaces_router)
api_router.include_router(repositories_router)
api_router.include_router(projects_router)
api_router.include_router(repo_profiles_router)
api_router.include_router(indexing_router)
api_router.include_router(github_router)
api_router.include_router(webhooks_router)
