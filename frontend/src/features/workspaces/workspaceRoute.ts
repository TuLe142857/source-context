import { useOutletContext, useParams } from 'react-router-dom';
import type { WorkspaceResponse } from '@/api/types/workspace';
import { ApiError, ErrorCode } from '@/api/types/common';

export interface WorkspaceOutletContext {
  workspace: WorkspaceResponse;
  /** Opens the Add repository dialog owned by the workspace header. */
  openAddRepository: () => void;
}

/** The workspace loaded by WorkspaceLayout, for its tab routes. */
export function useWorkspaceOutlet(): WorkspaceOutletContext {
  return useOutletContext<WorkspaceOutletContext>();
}

/** `:workspaceId` as a number, or null when it is not a valid id. */
export function useWorkspaceIdParam(): number | null {
  const { workspaceId } = useParams();
  const id = Number(workspaceId);
  return Number.isInteger(id) && id > 0 ? id : null;
}

/** Missing, deleted or no longer shared with the user: shown as "workspace not found". */
export function isWorkspaceNotFound(error: unknown): boolean {
  return (
    error instanceof ApiError &&
    (error.status === 404 ||
      error.status === 403 ||
      error.code === ErrorCode.RESOURCE_NOT_FOUND ||
      error.code === ErrorCode.FORBIDDEN)
  );
}
