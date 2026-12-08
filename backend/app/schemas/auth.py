from pydantic import BaseModel, EmailStr, Field

from app.schemas.user import UserResponse


class RegisterRequest(BaseModel):
    email: EmailStr


class RegisterVerifyRequest(BaseModel):
    email: EmailStr
    username: str
    password: str
    full_name: str | None = None
    otp: str


class UserLoginRequest(BaseModel):
    username_or_email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(description="Access token lifetime in seconds")
    refresh_token: str = Field(
        description="Opaque refresh token. Single use: each refresh returns a new one."
    )
    refresh_expires_in: int = Field(description="Refresh token lifetime in seconds")
    user: UserResponse


class RefreshTokenRequest(BaseModel):
    refresh_token: str | None = Field(
        default=None,
        description="Refresh token for clients without cookies (mobile). "
        "Web clients omit it and the refresh token cookie is used.",
    )


class ForgotPasswordRequest(BaseModel):
    username_or_email: str


class ForgotPasswordResponse(BaseModel):
    masked_email: str = Field(
        description="Where the code was sent, partly hidden, e.g. 'user***@gmail.com'."
    )


class ResetPasswordRequest(BaseModel):
    username_or_email: str
    otp: str
    new_password: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str
