/** Mirrors backend UserResponse. Note: is_active is a string in the backend schema, not boolean. */
export interface UserResponse {
  id: number;
  email: string;
  username: string;
  full_name?: string | null;
  is_active: string;
  github_installation_id?: number | null;
  github_username?: string | null;
}

/** Step 1: request an OTP for the given email. */
export interface RegisterRequest {
  email: string;
}

/** Step 2: verify the OTP and complete registration. */
export interface RegisterVerifyRequest {
  email: string;
  username: string;
  password: string;
  full_name?: string;
  otp: string;
}

export interface UserLoginRequest {
  username_or_email: string;
  password: string;
}

/**
 * Mirrors backend TokenResponse, returned by /auth/login, /auth/register/verify-otp
 * and /auth/refresh. The backend also sets both tokens as HttpOnly cookies, which
 * is what this web app relies on: the token fields are never stored client-side.
 */
export interface TokenResponse {
  access_token: string;
  token_type: string;
  /** Access token lifetime in seconds. */
  expires_in: number;
  refresh_token: string;
  /** Refresh token lifetime in seconds. */
  refresh_expires_in: number;
  user: UserResponse;
}

/** Request a password reset OTP by username or email. */
export interface ForgotPasswordRequest {
  username_or_email: string;
}

export interface ForgotPasswordResponse {
  /** Where the code was sent, partly hidden, e.g. 'user***@gmail.com'. */
  masked_email: string;
}

export interface ResetPasswordRequest {
  username_or_email: string;
  otp: string;
  new_password: string;
}

export interface ChangePasswordRequest {
  current_password: string;
  new_password: string;
}
