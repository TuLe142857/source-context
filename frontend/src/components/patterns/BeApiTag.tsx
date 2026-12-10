import { useTranslation } from 'react-i18next';
import { cn } from '@/lib/utils';

/**
 * DESIGN.md §6 BE API tag: put it right next to a value the backend does not return yet
 * (the value itself is mock data). Remove it when the API ships.
 */
export function BeApiTag({ field, className }: { field: string; className?: string }) {
  const { t } = useTranslation();
  return (
    <span
      title={t('beApi.hint')}
      className={cn(
        'inline-flex h-4.5 items-center rounded-chip border border-dashed border-warn px-1.5 align-middle text-tag whitespace-nowrap text-warn',
        className
      )}
    >
      {t('beApi.tag', { field })}
    </span>
  );
}
