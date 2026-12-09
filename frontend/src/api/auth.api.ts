import { clearServerSession, http } from './http';
import type {
  ChangePasswordRequest,
  ForgotPasswordRequest,
  ForgotPasswordResponse,
  RegisterRequest,
  RegisterVerifyRequest,
  ResetPasswordRequest,
  TokenResponse,
  UserLoginRequest,
  UserResponse,
} from './types/auth';

/** Step 1: sends an OTP to the given email. */
export function registerApi(data: RegisterRequest): Promise<void> {
  return http.post<void>('/auth/register', data).then(() => undefined);
}

/** Sends a new registration OTP (the previous one stops working). */
export function resendRegisterOtpApi(data: RegisterRequest): Promise<void> {
  return http.post<void>('/auth/register/resend-otp', data).then(() => undefined);
}

/** Step 2: verifies the OTP and creates the account. Sets the auth cookies. */
export function registerVerifyOtpApi(data: RegisterVerifyRequest): Promise<TokenResponse> {
  return http.post<TokenResponse>('/auth/register/verify-otp', data).then((res) => res.data);
}

/** Sets the auth cookies on success. */
export function loginApi(data: UserLoginRequest): Promise<TokenResponse> {
  return http.post<TokenResponse>('/auth/login', data).then((res) => res.data);
}

/** Revokes the tokens and clears the auth cookies. Never throws. */
export function logoutApi(): Promise<void> {
  return clearServerSession();
}

export function getMeApi(): Promise<UserResponse> {
  return http.get<UserResponse>('/auth/me').then((res) => res.data);
}

/** Sends a reset OTP to the account's email and returns that email masked. */
export function forgotPasswordApi(data: ForgotPasswordRequest): Promise<ForgotPasswordResponse> {
  return http
    .post<ForgotPasswordResponse>('/auth/password/forgot', data)
    .then((res) => res.data);
}

export function resetPasswordApi(data: ResetPasswordRequest): Promise<void> {
  return http.post<void>('/auth/password/reset', data).then(() => undefined);
}

export function changePasswordApi(data: ChangePasswordRequest): Promise<void> {
  return http.post<void>('/auth/password/change', data).then(() => undefined);
}
