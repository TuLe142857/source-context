import { z } from 'zod';

/**
 * Form schemas. Messages are `validation:` keys, translated by FormField.
 * PASSWORD_MIN is a design rule (AGENTS.md "Product decisions": the backend does not check it yet); the
 * `validation:passwordMin` text states the same number.
 */
export const PASSWORD_MIN = 8;

const required = z.string().trim().min(1, 'required');
const newPassword = z.string().min(1, 'required').min(PASSWORD_MIN, 'passwordMin');
const otp = z
  .string()
  .trim()
  .regex(/^\d{6}$/, 'otp');

export const loginSchema = z.object({
  username_or_email: required,
  password: z.string().min(1, 'required'),
});
export type LoginValues = z.infer<typeof loginSchema>;

export const registerEmailSchema = z.object({
  email: z.string().trim().min(1, 'required').email('email'),
});
export type RegisterEmailValues = z.infer<typeof registerEmailSchema>;

export const registerVerifySchema = z.object({
  otp,
  full_name: z.string().trim().max(100, 'nameMax'),
  username: required,
  password: newPassword,
});
export type RegisterVerifyValues = z.infer<typeof registerVerifySchema>;

export const forgotSchema = z.object({ username_or_email: required });
export type ForgotValues = z.infer<typeof forgotSchema>;

export const resetSchema = z
  .object({
    otp,
    new_password: newPassword,
    confirm: z.string().min(1, 'required'),
  })
  .refine((values) => values.new_password === values.confirm, {
    message: 'passwordMismatch',
    path: ['confirm'],
  });
export type ResetValues = z.infer<typeof resetSchema>;

export const changePasswordSchema = z
  .object({
    current_password: z.string().min(1, 'required'),
    new_password: newPassword,
    confirm: z.string().min(1, 'required'),
  })
  .refine((values) => values.new_password === values.confirm, {
    message: 'passwordMismatch',
    path: ['confirm'],
  });
export type ChangePasswordValues = z.infer<typeof changePasswordSchema>;
