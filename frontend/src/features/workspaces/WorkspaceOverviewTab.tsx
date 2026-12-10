import { useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { DangerZone } from '@/components/patterns/DangerZone';
import { StatusLabel } from '@/components/patterns/StatusLabel';
import { Button } from '@/components/ui/button';
import { StatusDot, type StatusTone } from '@/components/ui/status-dot';
import { useCurrentUser } from '@/features/auth/useCurrentUser';
import { useRepositoriesQuery } from '@/features/repositories/useRepositories';
import { formatNumber } from '@/lib/format';
import { DeleteWorkspaceDialog } from './components/DeleteWorkspaceDialog';
import { useWorkspaceMembersQuery } from './useWorkspaces';
import { useWorkspaceOutlet } from './workspaceRoute';

function Detail({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-small text-muted">{label}</dt>
      <dd className="font-medium [overflow-wrap:anywhere]">{children}</dd>
    </div>
  );
}

function Stat({ tone, label, value }: { tone: StatusTone; label: string; value: string }) {
  return (
    <div className="rounded-table border bg-surface px-5 py-4">
      <div className="flex items-center gap-2 text-small text-muted">
        <StatusDot tone={tone} />
        {label}
      </div>
      <div className="mt-1 text-h1">{value}</div>
    </div>
  );
}

/** `/workspaces/:id/overview` (canvas: WorkspaceOverview). */
export function WorkspaceOverviewTab() {
  const { t } = useTranslation('workspace');
  const { workspace } = useWorkspaceOutlet();
  const user = useCurrentUser();
  const repositories = useRepositoriesQuery(workspace.id).data;
  const members = useWorkspaceMembersQuery(workspace.id).data;
  const [deleteOpen, setDeleteOpen] = useState(false);

  const isOwner = workspace.owner_id === user.id;
  const owner = members?.find((member) => member.user_id === workspace.owner_id);
  const ownerName = isOwner
    ? user.full_name || user.username
    : (owner?.full_name ?? owner?.username ?? owner?.email ?? '—');
  const githubConnected = user.github_installation_id != null;

  const total = repositories?.length ?? 0;
  const count = (...statuses: string[]) =>
    repositories?.filter((repository) => statuses.includes(repository.index_status)).length ?? 0;

  return (
    <>
      <div className="grid grid-cols-[minmax(0,2fr)_minmax(0,1fr)] items-start gap-6 max-lg:grid-cols-1">
        <section aria-labelledby="ov-details" className="flex flex-col gap-3">
          <h2 id="ov-details" className="text-h2">
            {t('overview.details')}
          </h2>
          <dl className="grid grid-cols-2 gap-x-6 gap-y-4 rounded-table border bg-surface px-6 py-5 max-md:grid-cols-1">
            <Detail label={t('overview.name')}>{workspace.workspace_name}</Detail>
            <Detail label={t('overview.owner')}>
              {ownerName}
              {isOwner && <span className="text-muted"> · {t('overview.you')}</span>}
            </Detail>
            <Detail label={t('overview.description')}>{workspace.description || '—'}</Detail>
            <Detail label={t('overview.github')}>
              <StatusLabel tone={githubConnected ? 'ok' : 'none'}>
                {githubConnected
                  ? [
                      t('overview.githubConnected'),
                      user.github_username && `@${user.github_username}`,
                    ]
                      .filter(Boolean)
                      .join(' · ')
                  : t('overview.githubDisconnected')}
              </StatusLabel>
            </Detail>
            <Detail label={t('overview.repositories')}>
              {formatNumber(total)} ·{' '}
              <Link
                to="../repositories"
                relative="path"
                className="font-normal text-muted hover:text-fg"
              >
                {t('overview.viewAll')}
              </Link>
            </Detail>
            <Detail label={t('overview.members')}>
              {members ? formatNumber(members.length) : '—'} ·{' '}
              <Link
                to="../members"
                relative="path"
                className="font-normal text-muted hover:text-fg"
              >
                {t('overview.manage')}
              </Link>
            </Detail>
          </dl>
          <p className="text-small text-muted">{t('overview.readOnly')}</p>
        </section>

        <section aria-labelledby="ov-indexing" className="flex flex-col gap-3">
          <h2 id="ov-indexing" className="text-h2">
            {t('overview.indexing')}
          </h2>
          <div className="flex flex-col gap-2">
            <Stat
              tone="ok"
              label={t('overview.indexed')}
              value={`${formatNumber(count('INDEXED'))}/${formatNumber(total)}`}
            />
            <Stat
              tone="accent"
              label={t('overview.running')}
              value={formatNumber(count('INDEXING'))}
            />
            <Stat
              tone="warn"
              label={t('overview.needReindex')}
              value={formatNumber(count('OUTDATED', 'FAILED'))}
            />
          </div>
          <Link to="../indexing" relative="path" className="text-small text-muted hover:text-fg">
            {t('overview.history')}
          </Link>
        </section>
      </div>

      {isOwner && (
        <section aria-labelledby="ov-danger" className="flex flex-col gap-3">
          <h2 id="ov-danger" className="text-h2">
            {t('overview.danger')}
          </h2>
          <DangerZone
            title={t('overview.deleteTitle')}
            description={t('overview.deleteDescription')}
            action={
              <Button variant="danger" onClick={() => setDeleteOpen(true)}>
                {t('overview.deleteAction')}
              </Button>
            }
          />
          <p className="text-small text-muted">{t('overview.ownerOnly')}</p>
          <DeleteWorkspaceDialog
            workspace={workspace}
            repositoryCount={total}
            open={deleteOpen}
            onOpenChange={setDeleteOpen}
          />
        </section>
      )}
    </>
  );
}
