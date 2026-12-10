import { Outlet } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Delayed } from '@/components/patterns/Delayed';
import { LoadError } from '@/components/patterns/LoadError';
import { NotFoundState } from '@/components/patterns/NotFoundState';
import { PageHeader } from '@/components/patterns/PageHeader';
import { PageSkeleton } from '@/components/patterns/PageSkeleton';
import { TabNav } from '@/components/patterns/TabNav';
import { useRepositoriesQuery } from '@/hooks/useRepositories';
import { useWorkspaceMembersQuery, useWorkspaceQuery } from '@/hooks/useWorkspaces';
import { useGitHubReturn } from './useGitHubReturn';
import {
  isWorkspaceNotFound,
  useWorkspaceIdParam,
  type WorkspaceOutletContext,
} from './workspaceRoute';

/** `/workspaces/:id/*`: workspace title and the four tab links; each tab is its own route. */
export function WorkspaceLayout() {
  const { t } = useTranslation('workspace');
  const id = useWorkspaceIdParam();
  const workspaceQuery = useWorkspaceQuery(id ?? Number.NaN);
  const repositoriesQuery = useRepositoriesQuery(id ?? Number.NaN);
  const membersQuery = useWorkspaceMembersQuery(id ?? Number.NaN);
  useGitHubReturn(id);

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
  const context: WorkspaceOutletContext = { workspace };
  return (
    <>
      <PageHeader title={workspace.workspace_name} description={workspace.description} />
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
    </>
  );
}
