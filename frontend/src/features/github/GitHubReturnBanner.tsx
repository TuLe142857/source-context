import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Banner } from '@/components/patterns/Banner';
import { GitHubIcon } from '@/components/patterns/GitHubIcon';
import { Button } from '@/components/ui/button';
import { ME_QUERY_KEY } from '@/features/auth/useAuth';
import { useCurrentUser } from '@/features/auth/useCurrentUser';
import { useLinkInstallationMutation } from './useGitHub';

type ReturnState =
  { kind: 'connected' } | { kind: 'pending'; installationId: number } | { kind: 'failed' } | null;

const RETURN_PARAMS = ['github_connected', 'pending_installation_id', 'setup_action'];

function readReturnState(params: URLSearchParams): ReturnState {
  const pending = Number(params.get('pending_installation_id'));
  if (Number.isInteger(pending) && pending > 0) return { kind: 'pending', installationId: pending };
  if (params.get('github_connected') === 'true') return { kind: 'connected' };
  return null;
}

/**
 * Back from GitHub (requirements §8.3): the backend redirects to /workspaces or /workspaces/:id
 * with `?github_connected=true` or `?pending_installation_id=…`. Shows a banner, then removes
 * the parameters from the URL. A pending installation is linked only when the user clicks Link.
 */
export function GitHubReturnBanner({ workspaceId }: { workspaceId?: number }) {
  const { t } = useTranslation('workspace');
  const [searchParams, setSearchParams] = useSearchParams();
  const [state, setState] = useState<ReturnState>(() => readReturnState(searchParams));
  const queryClient = useQueryClient();
  const user = useCurrentUser();
  const link = useLinkInstallationMutation();

  const hasReturnParams = RETURN_PARAMS.some((name) => searchParams.has(name));
  useEffect(() => {
    if (!hasReturnParams) return;
    if (searchParams.get('github_connected') === 'true') {
      void queryClient.invalidateQueries({ queryKey: ME_QUERY_KEY });
    }
    setSearchParams(
      (previous) => {
        const next = new URLSearchParams(previous);
        RETURN_PARAMS.forEach((name) => next.delete(name));
        return next;
      },
      { replace: true }
    );
  }, [hasReturnParams, searchParams, setSearchParams, queryClient]);

  if (!state) return null;
  const dismiss = () => setState(null);

  if (state.kind === 'connected') {
    return (
      <Banner tone="ok" onDismiss={dismiss}>
        {user.github_username
          ? t('github.connected', { username: user.github_username })
          : t('github.connectedNoName')}
      </Banner>
    );
  }

  if (state.kind === 'failed') {
    return (
      <Banner
        tone="err"
        onDismiss={dismiss}
        actions={
          <Button size="sm" asChild>
            <Link to="/settings/github">{t('github.openSettings')}</Link>
          </Button>
        }
      >
        {t('github.linkFailed')}
      </Banner>
    );
  }

  return (
    <Banner
      tone="info"
      icon={<GitHubIcon size={16} />}
      actions={
        <>
          <Button size="sm" variant="ghost" onClick={dismiss} disabled={link.isPending}>
            {t('github.dismiss')}
          </Button>
          <Button
            size="sm"
            variant="primary"
            disabled={link.isPending}
            onClick={() =>
              link.mutate(
                { installation_id: state.installationId, workspace_id: workspaceId ?? null },
                {
                  onSuccess: () => setState({ kind: 'connected' }),
                  onError: () => setState({ kind: 'failed' }),
                }
              )
            }
          >
            {t('github.link')}
          </Button>
        </>
      }
    >
      {t('github.pending', { id: state.installationId })}
    </Banner>
  );
}
