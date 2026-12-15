import { http } from './http';
import type { GitHubInstallationInfo, GitHubStatusResponse } from './types/github';

/**
 * GitHub App id, name and installation URL, from the backend config: the
 * frontend knows nothing about the App by itself. `workspaceId` is where
 * GitHub sends the user back after installing.
 */
export function getGitHubInstallationApi(workspaceId?: number): Promise<GitHubInstallationInfo> {
  return http
    .get<GitHubInstallationInfo>('/github/installation', {
      params: workspaceId === undefined ? undefined : { workspace_id: workspaceId },
    })
    .then((res) => res.data);
}

/** GET /webhooks/status: whether the signed-in user has linked a GitHub App installation. */
export function getGitHubStatusApi(): Promise<GitHubStatusResponse> {
  return http.get<GitHubStatusResponse>('/webhooks/status').then((res) => res.data);
}

/** DELETE /webhooks/unlink: unlinks the installation from the user (the App stays installed). */
export function unlinkGitHubApi(): Promise<GitHubStatusResponse> {
  return http.delete<GitHubStatusResponse>('/webhooks/unlink').then((res) => res.data);
}
