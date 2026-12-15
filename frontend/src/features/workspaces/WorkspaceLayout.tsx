import { useState } from 'react';
import { Plus, RefreshCw } from 'lucide-react';
import { Outlet } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { BeApiTag } from '@/components/patterns/BeApiTag';
import { Delayed } from '@/components/patterns/Delayed';
import { LoadError } from '@/components/patterns/LoadError';
import { NotFoundState } from '@/components/patterns/NotFoundState';
import { PageHeader } from '@/components/patterns/PageHeader';
import { PageSkeleton } from '@/components/patterns/PageSkeleton';
import { TabNav } from '@/components/patterns/TabNav';
import { Button } from '@/components/ui/button';
import { useCurrentUser } from '@/features/auth/useCurrentUser';
import { GitHubReturnBanner } from '@/features/github/GitHubReturnBanner';
import { useIndexOutdated } from '@/features/indexing/useIndexOutdated';
import { AddRepositoryDialog } from '@/features/repositories/components/AddRepositoryDialog';
import { useRepositoriesQuery } from '@/features/repositories/useRepositories';
import { useWorkspaceMembersQuery, useWorkspaceQuery } from './useWorkspaces';
import {
  isWorkspaceNotFound,
  useWorkspaceIdParam,
  type WorkspaceOutletContext,
} from './workspaceRoute';

/** `/workspaces/:id/*`: header (title, owner, actions) and the four tab links. */
export function WorkspaceLayout() {
  const { t } = useTranslation('workspace');
  const user = useCurrentUser();
  const id = useWorkspaceIdParam();
  const workspaceQuery = useWorkspaceQuery(id ?? Number.NaN);
  const repositoriesQuery = useRepositoriesQuery(id ?? Number.NaN);
  const membersQuery = useWorkspaceMembersQuery(id ?? Number.NaN);
  const indexOutdated = useIndexOutdated(id ?? Number.NaN);
  const [addOpen, setAddOpen] = useState(false);

  if (id === null || isWorkspaceNotFound(workspaceQuery.error)) {
    return <NotFoundState title={t('notFound.title')} description={t('notFound.description')} />;
  }
  if (workspaceQuery.isError) {
    return (
      <LoadError
        title={t('loadError.title')}
        error={workspaceQuery.error}
        onRetry={() => void workspaceQuery.refetch()}
        retrying={workspaceQuery.isFetching}
      />
    );
  }
  if (!workspaceQuery.data) {
    return (
      <Delayed>
        <PageSkeleton />
      </Delayed>
    );
  }

  const workspace = workspaceQuery.data;
  const owner = membersQuery.data?.find((member) => member.user_id === workspace.owner_id);
  const ownerName =
    workspace.owner_id === user.id
      ? user.full_name || user.username
      : (owner?.full_name ?? owner?.username ?? owner?.email);
  // Nothing to index in an empty workspace: the button appears with the first repository.
  const hasRepositories = (repositoriesQuery.data?.length ?? 0) > 0;
  const context: WorkspaceOutletContext = { workspace, openAddRepository: () => setAddOpen(true) };

  return (
    <>
      <GitHubReturnBanner workspaceId={workspace.id} />
      <PageHeader
        title={workspace.workspace_name}
        description={workspace.description}
        meta={
          <span className="inline-flex flex-wrap items-center gap-x-1.5 gap-y-1">
            {ownerName && <span>{t('header.owner', { name: ownerName })} ·</span>}
            <span>{t('header.created', { date: '—' })}</span>
            <BeApiTag field="created_at" />
          </span>
        }
        actions={
          <>
            {hasRepositories && (
              <Button onClick={indexOutdated.run} disabled={indexOutdated.pending}>
                <RefreshCw aria-hidden />
                {t('header.indexOutdated')}
              </Button>
            )}
            <Button variant="primary" onClick={() => setAddOpen(true)}>
              <Plus aria-hidden />
              {t('header.addRepository')}
            </Button>
          </>
        }
      />
      <TabNav
        label={t('sections')}
        items={[
          { to: 'overview', label: t('tabs.overview') },
          {
            to: 'repositories',
            label: t('tabs.repositories'),
            count: repositoriesQuery.data?.length,
          },
          { to: 'members', label: t('tabs.members'), count: membersQuery.data?.length },
          { to: 'indexing', label: t('tabs.indexing') },
        ]}
      />
      <Outlet context={context} />
      <AddRepositoryDialog
        workspaceId={workspace.id}
        tracked={repositoriesQuery.data ?? []}
        open={addOpen}
        onOpenChange={setAddOpen}
      />
    </>
  );
}
