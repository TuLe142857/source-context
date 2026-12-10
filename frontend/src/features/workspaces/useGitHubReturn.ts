import { useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { linkGitHubInstallation } from '@/api/webhooks.api';

/**
 * LEGACY, moved unchanged from the old WorkspaceDetailPage so the GitHub App return keeps
 * working. Phase 4 replaces it with the banners of requirements §8.3 (link only on click,
 * translated text).
 */
export function useGitHubReturn(workspaceId: number | null): void {
  const [searchParams, setSearchParams] = useSearchParams();
  const queryClient = useQueryClient();

  useEffect(() => {
    if (workspaceId === null) return;
    const pendingInstallationId = searchParams.get('pending_installation_id');
    if (pendingInstallationId) {
      linkGitHubInstallation({
        installation_id: Number(pendingInstallationId),
        workspace_id: workspaceId,
      })
        .then(() => {
          toast.success('Liên kết tài khoản với GitHub App thành công!');
          void queryClient.invalidateQueries({ queryKey: ['auth', 'me'] });
          void queryClient.invalidateQueries({ queryKey: ['workspaces', workspaceId] });
        })
        .catch((err: unknown) => {
          toast.error(
            'Không thể liên kết GitHub App: ' + (err instanceof Error ? err.message : 'Lỗi')
          );
        })
        .finally(() => {
          setSearchParams(
            (prev) => {
              const next = new URLSearchParams(prev);
              next.delete('pending_installation_id');
              next.delete('setup_action');
              return next;
            },
            { replace: true }
          );
        });
      return;
    }

    if (searchParams.get('github_connected') === 'true') {
      toast.success('Liên kết tài khoản với GitHub App thành công!');
      void queryClient.invalidateQueries({ queryKey: ['auth', 'me'] });
      void queryClient.invalidateQueries({ queryKey: ['workspaces', workspaceId] });
      setSearchParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          next.delete('github_connected');
          return next;
        },
        { replace: true }
      );
    }
  }, [searchParams, setSearchParams, queryClient, workspaceId]);
}
