import { http } from './http';
import type { Paginated } from './types/common';
import type {
  IndexingJobResponse,
  IndexingJobStatus,
  TriggerIndexingRequest,
  TriggerWorkspaceIndexingRequest,
  WorkspaceIndexingResult,
} from './types/indexing';

export interface IndexingJobListParams {
  page?: number;
  per_page?: number;
  status?: IndexingJobStatus;
}

/**
 * Indexes the head commit of one repository.
 * 409 ACTION_CONFLICT if a job is running, ACTION_ALREADY_PERFORMED if the head
 * is already indexed (send `force: true` to index it again); 400 without projects.
 */
export function triggerRepositoryIndexApi(
  repositoryId: number,
  data?: TriggerIndexingRequest
): Promise<IndexingJobResponse> {
  return http
    .post<IndexingJobResponse>(`/repositories/${repositoryId}/indexing-jobs`, data ?? null)
    .then((res) => res.data);
}

/** Indexes the head of every repository of a workspace; repositories that cannot start are listed in `skipped`. */
export function triggerWorkspaceIndexApi(
  workspaceId: number,
  data?: TriggerWorkspaceIndexingRequest
): Promise<WorkspaceIndexingResult> {
  return http
    .post<WorkspaceIndexingResult>(`/workspaces/${workspaceId}/indexing-jobs`, data ?? null)
    .then((res) => res.data);
}

export function listWorkspaceIndexingJobsApi(
  workspaceId: number,
  params?: IndexingJobListParams
): Promise<Paginated<IndexingJobResponse>> {
  return http
    .get<Paginated<IndexingJobResponse>>(`/workspaces/${workspaceId}/indexing-jobs`, { params })
    .then((res) => res.data);
}

export function listRepositoryIndexingJobsApi(
  repositoryId: number,
  params?: IndexingJobListParams
): Promise<Paginated<IndexingJobResponse>> {
  return http
    .get<Paginated<IndexingJobResponse>>(`/repositories/${repositoryId}/indexing-jobs`, { params })
    .then((res) => res.data);
}

export function getIndexingJobApi(jobId: number): Promise<IndexingJobResponse> {
  return http.get<IndexingJobResponse>(`/indexing-jobs/${jobId}`).then((res) => res.data);
}
