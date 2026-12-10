import { useTranslation } from 'react-i18next';
import { StatusLabel } from '@/components/patterns/StatusLabel';
import type { MockIndexSummary } from '@/mocks/beApi';

/** Index summary of a workspace (mock until the backend returns it). */
export function IndexSummaryLabel({
  summary,
  className,
}: {
  summary: MockIndexSummary;
  className?: string;
}) {
  const { t } = useTranslation('workspace');
  switch (summary.kind) {
    case 'indexing':
      return (
        <StatusLabel tone="accent" className={className}>
          {t('indexSummary.indexing', { done: summary.done, total: summary.total })}
        </StatusLabel>
      );
    case 'indexed':
      return (
        <StatusLabel tone="ok" className={className}>
          {t('indexSummary.indexed')}
        </StatusLabel>
      );
    case 'outdated':
      return (
        <StatusLabel tone="warn" className={className}>
          {t('indexSummary.outdated', { count: summary.count })}
        </StatusLabel>
      );
    case 'failed':
      return (
        <StatusLabel tone="err" className={className}>
          {t('indexSummary.failed', { count: summary.count })}
        </StatusLabel>
      );
  }
}
