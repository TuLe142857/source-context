import { z } from 'zod';
import { SOURCE_LANGUAGES } from '@/api/types/project';

export const projectSchema = z.object({
  /** Relative to the repository root; '' is the whole repository (the backend normalises it). */
  path: z.string().trim(),
  language: z.enum(SOURCE_LANGUAGES),
});
export type ProjectValues = z.infer<typeof projectSchema>;

export const repositoryUrlSchema = z.object({
  git_url: z
    .string()
    .trim()
    .min(1, 'required')
    .regex(/^(https?:\/\/)?(www\.)?github\.com\/[^/\s]+\/[^/\s]+?(\.git)?\/?$/i, 'githubUrl'),
});
export type RepositoryUrlValues = z.infer<typeof repositoryUrlSchema>;
