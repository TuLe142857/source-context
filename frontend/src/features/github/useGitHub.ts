import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { getGitHubInstallationApi, getGitHubStatusApi, unlinkGitHubApi } from '@/api/github.api';
import type { GitHubLinkInstallationRequest } from '@/api/types/github';
import { linkGitHubInstallation } from '@/api/webhooks.api';
import { ME_QUERY_KEY } from '@/features/auth/useAuth';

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

/** Links a GitHub App installation to the signed-in user (only ever on an explicit click). */
export function useLinkInstallationMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: GitHubLinkInstallationRequest) => linkGitHubInstallation(data),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ME_QUERY_KEY });
      await queryClient.invalidateQueries({ queryKey: GITHUB_STATUS_KEY });
    },
  });
}

export const GITHUB_STATUS_KEY = ['github', 'status'] as const;

/** The signed-in user's GitHub App connection. */
export function useGitHubStatusQuery() {
  return useQuery({ queryKey: GITHUB_STATUS_KEY, queryFn: getGitHubStatusApi });
}

export function useUnlinkGitHubMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: unlinkGitHubApi,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ME_QUERY_KEY });
      await queryClient.invalidateQueries({ queryKey: GITHUB_STATUS_KEY });
    },
  });
}
