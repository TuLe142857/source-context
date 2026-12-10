import { useState } from 'react';
import { toast } from 'sonner';
import { ChevronLeft, ChevronRight, Loader2, RefreshCw } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { Skeleton } from '@/components/ui/skeleton';
import { JobStatusBadge } from './IndexingStatusBadge';
import { useTriggerWorkspaceIndexMutation, useWorkspaceIndexingJobsQuery } from '@/hooks/useIndexing';
import type { SkipReason } from '@/api/types/indexing';
import type { RepositoryResponse } from '@/api/types/repository';
import { formatDateTime } from '@/lib/format';
import { getErrorMessage } from '@/lib/errors';

const PER_PAGE = 20;

const SKIP_REASON_LABELS: Record<SkipReason, string> = {
  PROCESSING: 'đang index',
  NO_PROJECTS: 'chưa có sub-project',
  UP_TO_DATE: 'đã index commit mới nhất',
};

export function IndexingPanel({
  workspaceId,
  repositories,
}: {
  workspaceId: number;
  repositories: RepositoryResponse[];
}) {
  const [page, setPage] = useState(1);
  const jobsQuery = useWorkspaceIndexingJobsQuery(workspaceId, page, PER_PAGE);
  const triggerMutation = useTriggerWorkspaceIndexMutation(workspaceId);

  const repoLabels = new Map(repositories.map((r) => [r.id, `${r.name} @ ${r.branch_name}`]));
  const jobs = jobsQuery.data?.items ?? [];
  const meta = jobsQuery.data?.meta;

  const handleTrigger = () => {
    triggerMutation.mutate(
      { only_outdated: true },
      {
        onSuccess: ({ created = [], skipped = [] }) => {
          const skippedText = skipped
            .map((s) => `${repoLabels.get(s.repo_id) ?? `#${s.repo_id}`} (${SKIP_REASON_LABELS[s.reason as SkipReason] ?? s.reason})`)
            .join(', ');
          if (created.length === 0) {
            toast.info(
              skipped.length > 0
                ? `Không bắt đầu job nào. Bỏ qua: ${skippedText}.`
                : 'Không có repository nào cần index.'
            );
            return;
          }
          toast.success(
            `Đã bắt đầu ${created.length} job index.` + (skipped.length > 0 ? ` Bỏ qua: ${skippedText}.` : '')
          );
          setPage(1);
        },
        onError: (err) => toast.error(getErrorMessage(err)),
      }
    );
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div>
          <h3 className="font-semibold text-foreground">Indexing Jobs</h3>
          <p className="text-xs text-muted-foreground mt-1 max-w-2xl">
            Repository bật "tự động index" sẽ được index khi GitHub gửi sự kiện push. Nút bên cạnh index thủ
            công mọi repository chưa index, đã cũ hoặc bị lỗi.
          </p>
        </div>
        <Button variant="primary" size="sm" onClick={handleTrigger} disabled={triggerMutation.isPending}>
          {triggerMutation.isPending ? (
            <Loader2 className="w-4 h-4 animate-spin" />
          ) : (
            <RefreshCw className="w-4 h-4" />
          )}
          Index các repository cần cập nhật
        </Button>
      </div>

      <div className="glass-card rounded-2xl border overflow-hidden">
        {jobsQuery.isLoading ? (
          <div className="p-6 space-y-3">
            <Skeleton className="h-10 w-full" />
            <Skeleton className="h-10 w-full" />
          </div>
        ) : jobs.length > 0 ? (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Job</TableHead>
                <TableHead>Repository</TableHead>
                <TableHead>Commit</TableHead>
                <TableHead>Trạng thái</TableHead>
                <TableHead>Tiến độ</TableHead>
                <TableHead>Cập nhật</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {jobs.map((job) => (
                <TableRow key={job.id}>
                  <TableCell className="font-mono text-xs">#{job.id}</TableCell>
                  <TableCell className="text-xs">{repoLabels.get(job.repo_id) ?? `#${job.repo_id}`}</TableCell>
                  <TableCell className="font-mono text-xs" title={job.commit_sha}>
                    {job.commit_sha.slice(0, 12)}
                  </TableCell>
                  <TableCell>
                    <div className="space-y-1">
                      <JobStatusBadge status={job.status} />
                      {job.error_message && (
                        <p className="text-xs text-destructive max-w-xs truncate" title={job.error_message}>
                          {job.error_message}
                        </p>
                      )}
                    </div>
                  </TableCell>
                  <TableCell className="text-muted-foreground">{job.progress_pct}%</TableCell>
                  <TableCell className="text-muted-foreground">{formatDateTime(job.updated_at)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        ) : (
          <div className="p-10 text-center text-sm text-muted-foreground">
            Chưa có job lập chỉ mục nào. Thêm sub-project cho repository rồi bấm index để bắt đầu.
          </div>
        )}
      </div>

      {meta && meta.total_pages > 1 && (
        <div className="flex items-center justify-end gap-2 text-xs text-muted-foreground">
          <span>
            Trang {meta.current_page}/{meta.total_pages} · {meta.total_items} job
          </span>
          <Button
            variant="secondary"
            size="icon-sm"
            title="Trang trước"
            disabled={!meta.has_prev}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
          >
            <ChevronLeft className="w-3.5 h-3.5" />
          </Button>
          <Button
            variant="secondary"
            size="icon-sm"
            title="Trang sau"
            disabled={!meta.has_next}
            onClick={() => setPage((p) => p + 1)}
          >
            <ChevronRight className="w-3.5 h-3.5" />
          </Button>
        </div>
      )}
    </div>
  );
}
