import { useQuery } from '@tanstack/react-query';
import { getGitHubInstallationApi } from '@/api/github.api';

export const gitHubInstallationKey = (workspaceId?: number) =>
  ['github', 'installation', workspaceId ?? null] as const;

/** The configured GitHub App and its installation URL; changes only with the backend config. */
export function useGitHubInstallationQuery(workspaceId?: number) {
  return useQuery({
    queryKey: gitHubInstallationKey(workspaceId),
    queryFn: () => getGitHubInstallationApi(workspaceId),
    staleTime: Infinity,
  });
}
