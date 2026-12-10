import { useState } from 'react';
import { ArrowRight, Boxes, Plug, Plus, Search, XIcon } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { BeApiTag } from '@/components/patterns/BeApiTag';
import { Delayed } from '@/components/patterns/Delayed';
import { EmptyState } from '@/components/patterns/EmptyState';
import { LoadError } from '@/components/patterns/LoadError';
import { PageHeader } from '@/components/patterns/PageHeader';
import { PageSkeleton } from '@/components/patterns/PageSkeleton';
import { SegmentedControl } from '@/components/patterns/SegmentedControl';
import { Button } from '@/components/ui/button';
import { IconButton } from '@/components/ui/icon-button';
import { Input } from '@/components/ui/input';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { useCurrentUser } from '@/features/auth/useCurrentUser';
import { GitHubReturnBanner } from '@/features/github/GitHubReturnBanner';
import { formatNumber, formatRelativeTime } from '@/lib/format';
import { mockWorkspaceSummary } from '@/mocks/beApi';
import { CreateWorkspaceDialog } from '../components/CreateWorkspaceDialog';
import { IndexSummaryLabel } from '../components/IndexSummaryLabel';
import { useWorkspacesQuery } from '../useWorkspaces';

type Filter = 'all' | 'owned' | 'shared';

const HINT_STORAGE_KEY = 'sc-hint-mcp';

function readHintDismissed(): boolean {
  try {
    return localStorage.getItem(HINT_STORAGE_KEY) === 'dismissed';
  } catch {
    return false;
  }
}

function McpHint({ onDismiss }: { onDismiss: () => void }) {
  const { t } = useTranslation('workspace');
  return (
    <div
      role="note"
      className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-table border border-dashed bg-surface py-3 pr-3 pl-4"
    >
      <Plug aria-hidden className="size-4 flex-none text-muted" />
      <p className="min-w-0 flex-[1_1_320px]">
        <span className="font-semibold">{t('list.hint.title')}</span>{' '}
        <span className="text-muted">{t('list.hint.body')}</span>
      </p>
      <Button size="sm" asChild>
        <Link to="/settings/tokens">
          {t('list.hint.cta')}
          <ArrowRight aria-hidden />
        </Link>
      </Button>
      <IconButton size="sm" aria-label={t('list.hint.dismiss')} onClick={onDismiss}>
        <XIcon />
      </IconButton>
    </div>
  );
}

/** `/workspaces` (canvas: Main), the home screen. */
export function WorkspaceListPage() {
  const { t } = useTranslation('workspace');
  const user = useCurrentUser();
  const query = useWorkspacesQuery();
  const [createOpen, setCreateOpen] = useState(false);
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState<Filter>('all');
  const [hintDismissed, setHintDismissed] = useState(readHintDismissed);

  const dismissHint = () => {
    setHintDismissed(true);
    try {
      localStorage.setItem(HINT_STORAGE_KEY, 'dismissed');
    } catch {
      // Storage blocked: hidden for this page only.
    }
  };

  const createButton = (
    <Button variant="primary" onClick={() => setCreateOpen(true)}>
      <Plus aria-hidden />
      {t('list.create')}
    </Button>
  );

  const workspaces = query.data ?? [];
  const needle = search.trim().toLowerCase();
  const visible = workspaces.filter((workspace) => {
    if (filter === 'owned' && workspace.owner_id !== user.id) return false;
    if (filter === 'shared' && workspace.owner_id === user.id) return false;
    if (!needle) return true;
    return `${workspace.workspace_name} ${workspace.description ?? ''}`
      .toLowerCase()
      .includes(needle);
  });

  let body;
  if (query.isError) {
    body = (
      <LoadError
        title={t('list.title')}
        error={query.error}
        onRetry={() => void query.refetch()}
        retrying={query.isFetching}
      />
    );
  } else if (!query.data) {
    body = (
      <Delayed>
        <PageSkeleton />
      </Delayed>
    );
  } else if (workspaces.length === 0) {
    body = (
      <div className="flex flex-col gap-3">
        <EmptyState
          icon={<Boxes aria-hidden />}
          title={t('list.empty.title')}
          description={t('list.empty.description')}
          action={createButton}
        />
        <p className="text-center text-small text-muted">{t('list.empty.note')}</p>
      </div>
    );
  } else {
    body = (
      <>
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative max-w-90 flex-[1_1_260px]">
            <Search
              aria-hidden
              className="pointer-events-none absolute top-1/2 left-3 size-3.5 -translate-y-1/2 text-muted"
            />
            <Input
              type="search"
              aria-label={t('list.search')}
              placeholder={t('list.search')}
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              className="pl-8.5"
            />
          </div>
          <SegmentedControl
            size="md"
            label={t('list.filterLabel')}
            value={filter}
            onChange={setFilter}
            options={[
              { value: 'all', label: t('list.filter.all') },
              { value: 'owned', label: t('list.filter.owned') },
              { value: 'shared', label: t('list.filter.shared') },
            ]}
          />
        </div>

        {visible.length === 0 ? (
          <p className="rounded-table border border-dashed bg-surface px-4 py-6 text-center text-muted">
            {t('list.noMatch', { query: search.trim() })}
          </p>
        ) : (
          <>
            <div className="max-md:hidden">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>{t('list.columns.name')}</TableHead>
                    <TableHead className="whitespace-normal">
                      <span className="inline-flex flex-wrap items-center gap-1.5">
                        {t('list.columns.repositories')}
                        <BeApiTag field="repo_count" wrap />
                      </span>
                    </TableHead>
                    <TableHead className="whitespace-normal">
                      <span className="inline-flex flex-wrap items-center gap-1.5">
                        {t('list.columns.members')}
                        <BeApiTag field="member_count" wrap />
                      </span>
                    </TableHead>
                    <TableHead className="whitespace-normal">
                      <span className="inline-flex flex-wrap items-center gap-1.5">
                        {t('list.columns.index')}
                        <BeApiTag field="index summary" wrap />
                      </span>
                    </TableHead>
                    <TableHead className="whitespace-normal">
                      <span className="inline-flex flex-wrap items-center gap-1.5">
                        {t('list.columns.updated')}
                        <BeApiTag field="updated_at" wrap />
                      </span>
                    </TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {visible.map((workspace) => {
                    const summary = mockWorkspaceSummary(workspace.id);
                    return (
                      <TableRow key={workspace.id}>
                        <th scope="row" className="max-w-64 px-4 py-3 text-left font-normal">
                          <Link
                            to={`/workspaces/${workspace.id}`}
                            className="font-semibold hover:text-accent"
                          >
                            {workspace.workspace_name}
                          </Link>
                          {workspace.description && (
                            <p
                              className="truncate text-small text-muted"
                              title={workspace.description}
                            >
                              {workspace.description}
                            </p>
                          )}
                        </th>
                        <TableCell>{formatNumber(summary.repoCount)}</TableCell>
                        <TableCell>{formatNumber(summary.memberCount)}</TableCell>
                        <TableCell>
                          <IndexSummaryLabel
                            summary={summary.index}
                            className="whitespace-normal"
                          />
                        </TableCell>
                        <TableCell className="whitespace-nowrap text-muted">
                          {formatRelativeTime(summary.updatedAt)}
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </div>

            <div className="flex flex-col gap-2 md:hidden">
              <div className="flex flex-wrap gap-1.5">
                <BeApiTag field="repo_count" />
                <BeApiTag field="member_count" />
                <BeApiTag field="index summary" />
                <BeApiTag field="updated_at" />
              </div>
              <ul className="flex flex-col rounded-table border bg-surface">
                {visible.map((workspace) => {
                  const summary = mockWorkspaceSummary(workspace.id);
                  return (
                    <li
                      key={workspace.id}
                      className="flex flex-col gap-1 border-b px-4 py-3 last:border-b-0"
                    >
                      <Link to={`/workspaces/${workspace.id}`} className="font-semibold">
                        {workspace.workspace_name}
                      </Link>
                      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-small text-muted">
                        <IndexSummaryLabel summary={summary.index} />
                        <span>
                          {t('list.columns.repositories')} {formatNumber(summary.repoCount)} ·{' '}
                          {t('list.columns.members')} {formatNumber(summary.memberCount)}
                        </span>
                        <span>{formatRelativeTime(summary.updatedAt)}</span>
                      </div>
                    </li>
                  );
                })}
              </ul>
            </div>
          </>
        )}
        <p className="text-small text-muted">{t('list.count', { count: visible.length })}</p>
      </>
    );
  }

  return (
    <>
      <PageHeader title={t('list.title')} description={t('list.subtitle')} actions={createButton} />
      <GitHubReturnBanner />
      {!hintDismissed && <McpHint onDismiss={dismissHint} />}
      {body}
      <CreateWorkspaceDialog open={createOpen} onOpenChange={setCreateOpen} />
    </>
  );
}
