import { useTranslation } from 'react-i18next';
import { cn } from '@/lib/utils';

/**
 * DESIGN.md §6 BE API tag: put it right next to a value the backend does not return yet
 * (the value itself is mock data). Remove it when the API ships.
 * `wrap` lets the tag break over two lines, for narrow table headers.
 */
export function BeApiTag({
  field,
  wrap = false,
  className,
}: {
  field: string;
  wrap?: boolean;
  className?: string;
}) {
  const { t } = useTranslation();
  return (
    <span
      title={t('beApi.hint')}
      className={cn(
        'inline-flex items-center rounded-chip border border-dashed border-warn px-1.5 align-middle text-tag text-warn',
        wrap ? 'py-0.75 leading-snug' : 'h-4.5 whitespace-nowrap',
        className
      )}
    >
      {t('beApi.tag', { field })}
    </span>
  );
}
