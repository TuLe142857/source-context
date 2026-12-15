import type { Schemas } from './schema';

export type UserResponse = Schemas['UserResponse'];
export type RegisterRequest = Schemas['RegisterRequest'];
export type RegisterVerifyRequest = Schemas['RegisterVerifyRequest'];
export type UserLoginRequest = Schemas['UserLoginRequest'];
/** The tokens themselves are also set as HttpOnly cookies; the web app only uses `user`. */
export type TokenResponse = Schemas['TokenResponse'];
export type ForgotPasswordRequest = Schemas['ForgotPasswordRequest'];
export type ForgotPasswordResponse = Schemas['ForgotPasswordResponse'];
export type ResetPasswordRequest = Schemas['ResetPasswordRequest'];
export type ChangePasswordRequest = Schemas['ChangePasswordRequest'];
