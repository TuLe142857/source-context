import { z } from 'zod';

/** Expiry range is a design rule (AGENTS.md "Product decisions": the backend does not check it yet). */
export const EXPIRES_MIN_DAYS = 1;
export const EXPIRES_MAX_DAYS = 3650;

export const createTokenSchema = z.object({
  name: z.string().trim().min(1, 'required').max(100, 'nameMax'),
  /** Empty = never expires. */
  expires_in_days: z
    .string()
    .trim()
    .refine(
      (value) =>
        value === '' ||
        (/^\d+$/.test(value) &&
          Number(value) >= EXPIRES_MIN_DAYS &&
          Number(value) <= EXPIRES_MAX_DAYS),
      'expiresRange'
    ),
});
export type CreateTokenValues = z.infer<typeof createTokenSchema>;
