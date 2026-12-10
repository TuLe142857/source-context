import { useTranslation } from 'react-i18next';
import { cn } from '@/lib/utils';

/** Thin `--accent` bar for running jobs. `value` is 0–100. */
export function ProgressBar({
  value,
  label,
  showValue = true,
  className,
}: {
  value: number;
  /** Accessible name. */
  label: string;
  showValue?: boolean;
  className?: string;
}) {
  const { i18n } = useTranslation();
  const clamped = Math.min(100, Math.max(0, value));
  const percent = new Intl.NumberFormat(i18n.resolvedLanguage, { style: 'percent' }).format(
    clamped / 100
  );
  return (
    <span className={cn('inline-flex items-center gap-2 text-small text-muted', className)}>
      <span
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={clamped}
        className="block h-1 w-25 overflow-hidden rounded-full bg-subtle"
      >
        <span className="block h-full bg-accent" style={{ width: `${clamped}%` }} />
      </span>
      {showValue && percent}
    </span>
  );
}
