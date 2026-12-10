"""Authentication routes.

Endpoints that issue tokens return them in the JSON body (mobile clients send
them back in the ``Authorization`` header) and also set them as HttpOnly
cookies (web clients).
"""

from fastapi import APIRouter, BackgroundTasks

from app.api.deps import (
    AccessTokenCookie,
    AuthCredentials,
    AuthServiceDep,
    CurrentUser,
    RefreshTokenCookie,
)
from app.api.response import APIResponse, build_error_docs, ResponseSuccessSchema
from app.core import AppException, ErrorCode
from app.core.config import settings
from app.schemas.auth import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    RefreshTokenRequest,
    RegisterRequest,
    RegisterVerifyRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserLoginRequest,
)
from app.schemas.user import UserResponse

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _set_cookie(
    response: APIResponse, name: str, value: str, max_age: int, path: str
) -> None:
    security = settings.security
    response.set_cookie(
        name,
        value,
        max_age=max_age,
        path=path,
        domain=security.cookie_domain,
        secure=security.cookie_secure,
        httponly=True,
        samesite=security.cookie_samesite,
    )


def _delete_cookie(response: APIResponse, name: str, path: str) -> None:
    security = settings.security
    response.delete_cookie(
        name,
        path=path,
        domain=security.cookie_domain,
        secure=security.cookie_secure,
        httponly=True,
        samesite=security.cookie_samesite,
    )


def _set_auth_cookies(response: APIResponse, tokens: TokenResponse) -> None:
    """Stores both tokens as HttpOnly cookies on the response.

    The refresh cookie is scoped to the auth endpoints, so it is not sent
    with every API request.

    Args:
        response (APIResponse): Response to add the cookies to.
        tokens (TokenResponse): Newly issued tokens.
    """
    security = settings.security
    _set_cookie(
        response,
        security.access_cookie_name,
        tokens.access_token,
        tokens.expires_in,
        "/",
    )
    _set_cookie(
        response,
        security.refresh_cookie_name,
        tokens.refresh_token,
        tokens.refresh_expires_in,
        security.refresh_cookie_path,
    )


def _clear_auth_cookies(response: APIResponse) -> None:
    """Deletes both auth cookies (same path and attributes as when set).

    Args:
        response (APIResponse): Response to clear the cookies on.
    """
    security = settings.security
    _delete_cookie(response, security.access_cookie_name, "/")
    _delete_cookie(response, security.refresh_cookie_name, security.refresh_cookie_path)


def _token_response(tokens: TokenResponse, message: str | None = None) -> APIResponse:
    """Returns the tokens in the body and sets them as cookies.

    Args:
        tokens (TokenResponse): Newly issued tokens.
        message (str | None, optional): Message for the client. Defaults to None.

    Returns:
        APIResponse: Success response carrying the tokens.
    """
    response = APIResponse.ok(data=tokens, message=message)
    _set_auth_cookies(response, tokens)
    return response


@router.post(
    "/register",
    response_model=ResponseSuccessSchema,
    responses=build_error_docs(
        (ErrorCode.RESOURCE_ALREADY_EXISTS, "Email already registered"),
        ErrorCode.RATE_LIMIT_EXCEEDED,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="Register a new user (sends OTP verification email)",
)
async def register_user(
    payload: RegisterRequest, auth_service: AuthServiceDep, bg_task: BackgroundTasks
) -> APIResponse:
    await auth_service.register_user(payload, bg_task)
    return APIResponse.ok(
        message="OTP sent to your email. Please verify to complete registration."
    )


@router.post(
    "/register/resend-otp",
    response_model=ResponseSuccessSchema,
    responses=build_error_docs(
        (ErrorCode.RESOURCE_ALREADY_EXISTS, "Email already registered"),
        (ErrorCode.RATE_LIMIT_EXCEEDED, "Please wait before requesting a new code"),
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="Resend the registration OTP (invalidates the previous one)",
)
async def resend_registration_otp(
    payload: RegisterRequest, auth_service: AuthServiceDep, bg_task: BackgroundTasks
) -> APIResponse:
    await auth_service.resend_registration_otp(payload, bg_task)
    return APIResponse.ok(message="A new OTP has been sent to your email.")


@router.post(
    "/register/verify-otp",
    response_model=ResponseSuccessSchema[TokenResponse],
    responses=build_error_docs(
        ErrorCode.INVALID_CODE,
        ErrorCode.CODE_EXPIRED,
        ErrorCode.BAD_REQUEST,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="Verify OTP and create the user account",
)
async def verify_registration_otp(
    payload: RegisterVerifyRequest,
    auth_service: AuthServiceDep,
) -> APIResponse:
    result = await auth_service.verify_registration_otp(payload)
    return _token_response(result)


@router.post(
    "/login",
    response_model=ResponseSuccessSchema[TokenResponse],
    responses=build_error_docs(
        ErrorCode.INVALID_CREDENTIALS,
        ErrorCode.USER_INACTIVE,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="Login user",
)
async def login_user(
    payload: UserLoginRequest,
    auth_service: AuthServiceDep,
) -> APIResponse:
    result = await auth_service.login_user(payload)
    return _token_response(result)


@router.post(
    "/refresh",
    response_model=ResponseSuccessSchema[TokenResponse],
    responses=build_error_docs(
        ErrorCode.INVALID_REFRESH_TOKEN,
        ErrorCode.USER_INACTIVE,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="Exchange a refresh token for a new access/refresh token pair",
    description=(
        "Send the refresh token in the body (mobile) or let the browser send the "
        "refresh token cookie (web); the body wins if both are present. Refresh "
        "tokens are single use: keep the new `refresh_token`."
    ),
)
async def refresh_tokens(
    auth_service: AuthServiceDep,
    refresh_cookie: RefreshTokenCookie,
    payload: RefreshTokenRequest | None = None,
) -> APIResponse:
    refresh_token = (payload.refresh_token if payload else None) or refresh_cookie
    if not refresh_token:
        raise AppException(
            error_code=ErrorCode.INVALID_REFRESH_TOKEN,
            message="A refresh token is required.",
        )
    result = await auth_service.refresh_tokens(refresh_token)
    return _token_response(result)


@router.post(
    "/logout",
    response_model=ResponseSuccessSchema[None],
    responses=build_error_docs(ErrorCode.UNKNOWN_ERROR),
    summary="Logout the current session",
    description=(
        "Removes the refresh token (body or cookie) from the allowlist, "
        "blacklists the access token (Bearer header or cookie) and clears the "
        "auth cookies. Works with expired tokens, and succeeds even if the "
        "tokens are already invalid."
    ),
)
async def logout(
    auth_service: AuthServiceDep,
    credentials: AuthCredentials,
    access_cookie: AccessTokenCookie,
    refresh_cookie: RefreshTokenCookie,
    payload: RefreshTokenRequest | None = None,
) -> APIResponse:
    refresh_token = (payload.refresh_token if payload else None) or refresh_cookie
    access_token = (credentials.credentials if credentials else None) or access_cookie
    await auth_service.logout(refresh_token=refresh_token, access_token=access_token)

    response = APIResponse.ok(message="Logged out successfully.")
    _clear_auth_cookies(response)
    return response


@router.post(
    "/password/forgot",
    response_model=ResponseSuccessSchema[ForgotPasswordResponse],
    responses=build_error_docs(
        (ErrorCode.RESOURCE_NOT_FOUND, "No account found with this username"),
        (ErrorCode.RATE_LIMIT_EXCEEDED, "Please wait before requesting a new code"),
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="Request a password reset OTP by username or email",
    description=(
        "Sends the code to the account's email and returns that email masked "
        "(e.g. `user***@gmail.com`) for display. An unknown email gets the same "
        "answer as a registered one; an unknown username is a 404."
    ),
)
async def forgot_password(
    payload: ForgotPasswordRequest,
    auth_service: AuthServiceDep,
    bg_task: BackgroundTasks,
) -> APIResponse:
    result = await auth_service.forgot_password(payload, bg_task)
    return APIResponse.ok(
        data=result,
        message=f"If an account exists, a reset code has been sent to {result.masked_email}.",
    )


@router.post(
    "/password/reset",
    response_model=ResponseSuccessSchema[None],
    responses=build_error_docs(
        ErrorCode.INVALID_CODE,
        ErrorCode.CODE_EXPIRED,
        ErrorCode.VALIDATION_ERROR,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="Reset the password with the emailed OTP",
)
async def reset_password(
    payload: ResetPasswordRequest,
    auth_service: AuthServiceDep,
) -> APIResponse:
    await auth_service.reset_password(payload)
    return APIResponse.ok(
        message="Password has been reset. Please log in with your new password."
    )


@router.post(
    "/password/change",
    response_model=ResponseSuccessSchema[None],
    responses=build_error_docs(
        ErrorCode.UNAUTHORIZED,
        (ErrorCode.INVALID_CREDENTIALS, "Current password is incorrect"),
        ErrorCode.BAD_REQUEST,
        ErrorCode.VALIDATION_ERROR,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="Change the password of the current user",
)
async def change_password(
    payload: ChangePasswordRequest,
    current_user: CurrentUser,
    auth_service: AuthServiceDep,
) -> APIResponse:
    await auth_service.change_password(current_user, payload)
    return APIResponse.ok(message="Password changed successfully.")


@router.get(
    "/me",
    response_model=ResponseSuccessSchema[UserResponse],
    responses=build_error_docs(
        ErrorCode.UNAUTHORIZED,
        ErrorCode.UNKNOWN_ERROR,
    ),
    summary="Get profile of currently authenticated user",
)
async def get_me(
    current_user: CurrentUser,
    auth_service: AuthServiceDep,
) -> APIResponse:
    result = await auth_service.get_me(current_user)
    return APIResponse.ok(data=result)
