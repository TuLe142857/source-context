import { http } from './http';
import type { GitHubInstallationInfo } from './types/github';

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
