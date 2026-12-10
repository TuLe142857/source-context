import { CircleAlert, RefreshCw } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/button';
import { useErrorMessage } from '@/lib/useErrorMessage';

/** Shown in place of content that failed to load, with Retry (requirements §8.4). */
export function LoadError({
  title,
  error,
  onRetry,
  retrying = false,
}: {
  title: string;
  error?: unknown;
  onRetry: () => void;
  retrying?: boolean;
}) {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center gap-x-3 gap-y-2.5 rounded-table border bg-surface px-4 py-3.5"
    >
      <CircleAlert aria-hidden className="size-4 flex-none text-err" />
      <div className="min-w-0 flex-[1_1_280px]">
        <p className="font-semibold">{title}</p>
        <p className="text-muted">
          {error === undefined ? t('loadError.description') : errorMessage(error)}
        </p>
      </div>
      <Button size="sm" onClick={onRetry} disabled={retrying}>
        <RefreshCw aria-hidden className={retrying ? 'animate-spin' : undefined} />
        {t('actions.retry')}
      </Button>
    </div>
  );
}
