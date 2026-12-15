import { useTranslation } from 'react-i18next';
import type { IndexingJobStatus } from '@/api/types/indexing';
import { StatusLabel } from '@/components/patterns/StatusLabel';
import type { StatusTone } from '@/components/ui/status-dot';

const tone: Record<IndexingJobStatus, StatusTone> = {
  PROCESSING: 'accent',
  SUCCESS: 'ok',
  FAILED: 'err',
};

export function JobStatusLabel({ status }: { status: IndexingJobStatus }) {
  const { t } = useTranslation('indexing');
  return <StatusLabel tone={tone[status]}>{t(`status.${status}`)}</StatusLabel>;
}
