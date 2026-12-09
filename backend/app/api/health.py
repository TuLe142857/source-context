from fastapi import APIRouter

from app.schemas.common import HealthResponse

router = APIRouter(tags=["Health Check"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Check backend health",
)
def read_health() -> HealthResponse:
    """Health check endpoint."""

    return HealthResponse(status="ok")
