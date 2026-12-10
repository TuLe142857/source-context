import { FolderGit2, Plus } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import type { RepositoryIndexStatus } from '@/api/types/repository';
import { EmptyState } from '@/components/patterns/EmptyState';
import { GitHubIcon } from '@/components/patterns/GitHubIcon';
import { StatusLabel } from '@/components/patterns/StatusLabel';
import { Button } from '@/components/ui/button';
import { useCurrentUser } from '@/features/auth/useCurrentUser';
import { RepositoryCard } from '@/features/repositories/components/RepositoryCard';
import { repositoryTone } from '@/features/repositories/status';
import { useRepositoriesQuery } from '@/features/repositories/useRepositories';
import { TabQueryState } from './TabQueryState';
import { useWorkspaceOutlet } from './workspaceRoute';

const STATUS_ORDER: RepositoryIndexStatus[] = [
  'INDEXED',
  'INDEXING',
  'OUTDATED',
  'FAILED',
  'UNINDEXED',
];

/** `/workspaces/:id/repositories` (canvas: Repositories): one card per tracked branch. */
export function WorkspaceRepositoriesTab() {
  const { t } = useTranslation('repository');
  const { t: tw } = useTranslation('workspace');
  const { workspace, openAddRepository } = useWorkspaceOutlet();
  const user = useCurrentUser();
  const query = useRepositoriesQuery(workspace.id);
  const githubConnected = user.github_installation_id != null;

  return (
    <TabQueryState query={query}>
      {(repositories) =>
        repositories.length === 0 ? (
          <div className="flex flex-col gap-3">
            <EmptyState
              icon={<FolderGit2 aria-hidden />}
              title={t('empty.title')}
              description={t('empty.description')}
              action={
                <Button variant="primary" onClick={openAddRepository}>
                  <Plus aria-hidden />
                  {t('add.title')}
                </Button>
              }
            />
            <p className="text-center text-small text-muted">{t('empty.note')}</p>
          </div>
        ) : (
          <>
            <div className="flex flex-wrap gap-x-6 gap-y-2 text-small text-muted">
              {STATUS_ORDER.map((status) => {
                const count = repositories.filter((r) => r.index_status === status).length;
                return count > 0 ? (
                  <StatusLabel key={status} tone={repositoryTone[status]}>
                    {t(`counts.${status}`, { count })}
                  </StatusLabel>
                ) : null;
              })}
            </div>
            <section aria-labelledby="repositories-heading" className="flex flex-col gap-3">
              {/* Keeps the heading order h1 → h2 → card h3 for screen readers. */}
              <h2 id="repositories-heading" className="sr-only">
                {tw('tabs.repositories')}
              </h2>
              {repositories.map((repository) => (
                <RepositoryCard key={repository.id} repository={repository} />
              ))}
            </section>
            <div className="flex flex-wrap items-center gap-2.5 text-small text-muted">
              <GitHubIcon size={14} />
              <span>{githubConnected ? t('github.connected') : t('github.disconnected')}</span>
              <Link to="/settings/github" className="text-fg underline underline-offset-3">
                {githubConnected ? t('github.manage') : t('github.connect')}
              </Link>
            </div>
          </>
        )
      }
    </TabQueryState>
  );
}
