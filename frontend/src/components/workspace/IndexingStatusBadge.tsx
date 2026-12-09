import { Badge } from '@/components/ui/badge';
import type { IndexingJobStatus } from '@/api/types/indexing';
import type { ProjectIndexStatus } from '@/api/types/project';
import type { RepositoryIndexStatus } from '@/api/types/repository';

const STATUS_STYLES: Record<RepositoryIndexStatus, string> = {
  UNINDEXED: 'bg-muted text-muted-foreground border-border',
  INDEXING: 'bg-sky-500/15 text-sky-400 border-sky-500/30 animate-pulse',
  INDEXED: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30',
  OUTDATED: 'bg-amber-500/15 text-amber-400 border-amber-500/30',
  FAILED: 'bg-destructive/15 text-destructive border-destructive/30',
};

const STATUS_LABELS: Record<RepositoryIndexStatus, string> = {
  UNINDEXED: 'Chưa index',
  INDEXING: 'Đang index',
  INDEXED: 'Đã index',
  OUTDATED: 'Cần index lại',
  FAILED: 'Lỗi index',
};

/** Index status of a repository head or of a project (a subset of the same values). */
export function IndexingStatusBadge({ status }: { status: RepositoryIndexStatus | ProjectIndexStatus }) {
  return <Badge className={STATUS_STYLES[status]}>{STATUS_LABELS[status]}</Badge>;
}

const JOB_STATUS_STYLES: Record<IndexingJobStatus, string> = {
  PROCESSING: 'bg-sky-500/15 text-sky-400 border-sky-500/30 animate-pulse',
  SUCCESS: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30',
  FAILED: 'bg-destructive/15 text-destructive border-destructive/30',
};

const JOB_STATUS_LABELS: Record<IndexingJobStatus, string> = {
  PROCESSING: 'Đang chạy',
  SUCCESS: 'Thành công',
  FAILED: 'Thất bại',
};

export function JobStatusBadge({ status }: { status: IndexingJobStatus }) {
  return <Badge className={JOB_STATUS_STYLES[status]}>{JOB_STATUS_LABELS[status]}</Badge>;
}
