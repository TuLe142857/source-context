"""Common API response schemas."""

from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Response returned by the backend health endpoint."""

    status: Literal["ok"] = "ok"


class ErrorResponse(BaseModel):
    """Standard application error response."""

    code: str
    message: str
