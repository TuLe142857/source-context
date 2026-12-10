import { RefreshCw } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type { IndexingJobResponse } from '@/api/types/indexing';
import type { RepositoryResponse } from '@/api/types/repository';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { formatDateTime } from '@/lib/format';
import { notify } from '@/lib/notify';
import { useTriggerRepositoryIndexMutation } from '../useIndexing';

/** "View error" (canvas: Dialogs · Indexing failed): the job's log and a Re-index action. */
export function IndexErrorDialog({
  job,
  repository,
  onOpenChange,
}: {
  job: IndexingJobResponse | null;
  repository: RepositoryResponse | undefined;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation('indexing');
  const { t: tc } = useTranslation();
  const reindex = useTriggerRepositoryIndexMutation(repository?.workspace_id ?? Number.NaN);

  const onReindex = () => {
    if (!repository) return;
    reindex.mutate(
      { repositoryId: repository.id, force: true },
      {
        onSuccess: () => {
          notify.success(
            t('error.reindexStarted'),
            `${repository.name} · ${repository.branch_name}`
          );
          onOpenChange(false);
        },
        onError: (error) => notify.error(error),
      }
    );
  };

  return (
    <Dialog open={job !== null} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t('error.title')}</DialogTitle>
          {job && (
            <DialogDescription>
              {repository ? `${repository.name} · ${repository.branch_name} · ` : ''}
              <span className="font-mono">{job.commit_sha.slice(0, 7)}</span>
            </DialogDescription>
          )}
        </DialogHeader>
        {job && (
          <>
            <dl className="flex flex-wrap gap-x-6 gap-y-1 text-small">
              <div className="flex gap-2">
                <dt className="text-muted">{t('error.time')}</dt>
                <dd>{formatDateTime(job.updated_at)}</dd>
              </div>
              <div className="text-muted">
                {t('error.stoppedAt', { percent: job.progress_pct })}
              </div>
            </dl>
            <pre className="max-h-60 overflow-auto rounded-table border bg-bg p-3 text-small [overflow-wrap:anywhere] whitespace-pre-wrap">
              {job.error_message || t('error.noLog')}
            </pre>
          </>
        )}
        <DialogFooter>
          <DialogClose asChild>
            <Button>{tc('actions.close')}</Button>
          </DialogClose>
          {repository && (
            <Button variant="primary" onClick={onReindex} disabled={reindex.isPending}>
              <RefreshCw aria-hidden />
              {t('error.reindex')}
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
