import type { ReactNode } from 'react';
import type { UseQueryResult } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Delayed } from '@/components/patterns/Delayed';
import { LoadError } from '@/components/patterns/LoadError';
import { PageSkeleton } from '@/components/patterns/PageSkeleton';

/** Loading (skeleton after 300ms) and load-error states for a tab's query, then its content. */
export function TabQueryState<T>({
  query,
  children,
}: {
  query: UseQueryResult<T>;
  children: (data: T) => ReactNode;
}) {
  const { t } = useTranslation();
  if (query.isError) {
    return (
      <LoadError
        title={t('loadError.title')}
        error={query.error}
        onRetry={() => void query.refetch()}
        retrying={query.isFetching}
      />
    );
  }
  if (query.data === undefined) {
    return (
      <Delayed>
        <PageSkeleton />
      </Delayed>
    );
  }
  return children(query.data);
}
