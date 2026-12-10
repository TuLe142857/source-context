"""FastAPI exception handlers that turn exceptions into APIResponse errors."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import HTTPException, RequestValidationError
from sqlalchemy.exc import IntegrityError

from app.api.response import APIResponse
from app.core import AppException, ErrorCode

logger = logging.getLogger(__name__)


def register_exception_handlers(app: FastAPI) -> None:
    """Register application exception handlers."""

    @app.exception_handler(AppException)
    def app_exception_handler(request: Request, exc: AppException) -> APIResponse:
        return APIResponse.error(exc.error_code, exc.message)

    @app.exception_handler(IntegrityError)
    def sqlalchemy_integrity_error_handler(
        request: Request, exc: IntegrityError
    ) -> APIResponse:
        return APIResponse.error(ErrorCode.DATA_INTEGRITY_ERROR, str(exc))

    @app.exception_handler(RequestValidationError)
    def request_validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> APIResponse:
        return APIResponse.error(ErrorCode.VALIDATION_ERROR, str(exc.errors()))

    @app.exception_handler(HTTPException)
    def http_exception_handler(request: Request, exc: HTTPException) -> APIResponse:
        return APIResponse.error(ErrorCode.UNKNOWN_ERROR, str(exc))

    @app.exception_handler(Exception)
    def unexpected_exception_handler(request: Request, exc: Exception) -> APIResponse:
        logger.warning("Unexpected exception occurred")
        return APIResponse.error(ErrorCode.UNKNOWN_ERROR, str(exc))
