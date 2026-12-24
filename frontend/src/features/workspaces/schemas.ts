import { z } from 'zod';

export const createWorkspaceSchema = z.object({
  workspace_name: z.string().trim().min(1, 'required').max(100, 'nameMax'),
  description: z.string().trim(),
});
export type CreateWorkspaceValues = z.infer<typeof createWorkspaceSchema>;

export const addMemberSchema = z.object({
  email: z.string().trim().min(1, 'required').email('email'),
});
export type AddMemberValues = z.infer<typeof addMemberSchema>;
