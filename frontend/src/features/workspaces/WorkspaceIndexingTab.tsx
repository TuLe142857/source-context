import { useState } from 'react';
import { ChevronLeft, ChevronRight, History, RefreshCw } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type { IndexingJobResponse } from '@/api/types/indexing';
import { EmptyState } from '@/components/patterns/EmptyState';
import { ProgressBar } from '@/components/patterns/ProgressBar';
import { Button } from '@/components/ui/button';
import { IconButton } from '@/components/ui/icon-button';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { IndexErrorDialog } from '@/features/indexing/components/IndexErrorDialog';
import { JobStatusLabel } from '@/features/indexing/components/JobStatusLabel';
import { useIndexOutdated } from '@/features/indexing/useIndexOutdated';
import { useWorkspaceIndexingJobsQuery } from '@/features/indexing/useIndexing';
import { useRepositoriesQuery } from '@/features/repositories/useRepositories';
import { formatRelativeTime } from '@/lib/format';
import { TabQueryState } from './TabQueryState';
import { useWorkspaceOutlet } from './workspaceRoute';

const PER_PAGE = 20;

/** `/workspaces/:id/indexing`: job history, newest first. */
export function WorkspaceIndexingTab() {
  const { t } = useTranslation('indexing');
  const { workspace } = useWorkspaceOutlet();
  const [page, setPage] = useState(1);
  const [errorJob, setErrorJob] = useState<IndexingJobResponse | null>(null);
  const query = useWorkspaceIndexingJobsQuery(workspace.id, page, PER_PAGE);
  const repositories = useRepositoriesQuery(workspace.id).data ?? [];
  const repositoryOf = (job: IndexingJobResponse) =>
    repositories.find((repository) => repository.id === job.repo_id);
  const indexOutdated = useIndexOutdated(workspace.id);

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="flex items-center gap-2 text-small text-muted">
          <RefreshCw aria-hidden className="size-3.5" />
          {t('autoRefresh')}
        </p>
        {repositories.length > 0 && (
          <Button size="sm" onClick={indexOutdated.run} disabled={indexOutdated.pending}>
            <RefreshCw aria-hidden />
            {t('indexOutdated')}
          </Button>
        )}
      </div>

      <TabQueryState query={query}>
        {({ items, meta }) => {
          if (meta.total_items === 0) {
            return (
              <EmptyState
                icon={<History aria-hidden />}
                title={t('empty.title')}
                description={t('empty.description')}
              />
            );
          }
          const from = (meta.current_page - 1) * meta.per_page + 1;
          const to = from + items.length - 1;
          return (
            <>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>{t('columns.job')}</TableHead>
                    <TableHead>{t('columns.repository')}</TableHead>
                    <TableHead className="max-md:hidden">{t('columns.commit')}</TableHead>
                    <TableHead className="max-md:hidden">{t('columns.progress')}</TableHead>
                    <TableHead>{t('columns.status')}</TableHead>
                    <TableHead className="max-md:hidden">{t('columns.updated')}</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {items.map((job) => {
                    const repository = repositoryOf(job);
                    return (
                      <TableRow key={job.id}>
                        <th scope="row" className="px-4 py-3 text-left font-semibold">
                          #{job.id}
                        </th>
                        <TableCell>
                          <div className="font-medium">{repository?.name ?? `#${job.repo_id}`}</div>
                          {repository && (
                            <div className="text-small text-muted">{repository.branch_name}</div>
                          )}
                        </TableCell>
                        <TableCell className="font-mono max-md:hidden">
                          {job.commit_sha.slice(0, 7)}
                        </TableCell>
                        <TableCell className="max-md:hidden">
                          <ProgressBar value={job.progress_pct} label={t('progressLabel')} />
                        </TableCell>
                        <TableCell>
                          <JobStatusLabel status={job.status} />
                          {job.status === 'FAILED' && (
                            <div>
                              <button
                                type="button"
                                onClick={() => setErrorJob(job)}
                                className="cursor-pointer text-small text-muted underline underline-offset-3 hover:text-fg"
                              >
                                {t('viewError')}
                              </button>
                            </div>
                          )}
                        </TableCell>
                        <TableCell className="whitespace-nowrap text-muted max-md:hidden">
                          {formatRelativeTime(job.updated_at)}
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
              <div className="flex items-center justify-between gap-3 text-small text-muted">
                <span>{t('range', { from, to, total: meta.total_items })}</span>
                <div className="flex gap-1">
                  <IconButton
                    aria-label={t('previous')}
                    disabled={!meta.has_prev}
                    onClick={() => setPage((value) => Math.max(1, value - 1))}
                  >
                    <ChevronLeft />
                  </IconButton>
                  <IconButton
                    aria-label={t('next')}
                    disabled={!meta.has_next}
                    onClick={() => setPage((value) => value + 1)}
                  >
                    <ChevronRight />
                  </IconButton>
                </div>
              </div>
            </>
          );
        }}
      </TabQueryState>

      <IndexErrorDialog
        job={errorJob}
        repository={errorJob ? repositoryOf(errorJob) : undefined}
        onOpenChange={(open) => !open && setErrorJob(null)}
      />
    </>
  );
}
