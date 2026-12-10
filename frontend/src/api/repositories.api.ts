import { http } from './http';
import type {
  RemoteBranchesResponse,
  RepositoryCreateRequest,
  RepositoryListParams,
  RepositoryResponse,
  RepositoryUpdateRequest,
} from './types/repository';

/** GitHub utility: remote branches of a repository URL, default branch first. */
export function listGitHubBranchesApi(gitUrl: string): Promise<RemoteBranchesResponse> {
  return http
    .get<RemoteBranchesResponse>('/github/branches', { params: { git_url: gitUrl } })
    .then((res) => res.data);
}

/** Repositories (one per tracked branch) of a workspace, with projects and computed index status. */
export function listRepositoriesApi(
  workspaceId: number,
  params?: RepositoryListParams
): Promise<RepositoryResponse[]> {
  return http
    .get<RepositoryResponse[]>(`/workspaces/${workspaceId}/repositories`, { params })
    .then((res) => res.data);
}

/** Tracks one branch of a GitHub repository; 409 if the workspace already tracks it. */
export function createRepositoryApi(
  workspaceId: number,
  data: RepositoryCreateRequest
): Promise<RepositoryResponse> {
  return http
    .post<RepositoryResponse>(`/workspaces/${workspaceId}/repositories`, data)
    .then((res) => res.data);
}

export function getRepositoryApi(repositoryId: number): Promise<RepositoryResponse> {
  return http.get<RepositoryResponse>(`/repositories/${repositoryId}`).then((res) => res.data);
}

export function updateRepositoryApi(
  repositoryId: number,
  data: RepositoryUpdateRequest
): Promise<RepositoryResponse> {
  return http
    .patch<RepositoryResponse>(`/repositories/${repositoryId}`, data)
    .then((res) => res.data);
}

/** 409 RESOURCE_IN_USE while the repository is indexing. */
export function deleteRepositoryApi(repositoryId: number): Promise<void> {
  return http.delete(`/repositories/${repositoryId}`).then(() => undefined);
}

/** Reads the branch head from GitHub; the backend auto-indexes it if it moved and auto_index is on. */
export function syncRepositoryHeadApi(repositoryId: number): Promise<RepositoryResponse> {
  return http
    .post<RepositoryResponse>(`/repositories/${repositoryId}/sync`)
    .then((res) => res.data);
}
