import { useTranslation } from 'react-i18next';
import { cn } from '@/lib/utils';

/** "Step 1/2" with one bar per step (canvas: Register, ForgotPassword). */
export function StepIndicator({ current, total }: { current: number; total: number }) {
  const { t } = useTranslation('auth');
  return (
    <div className="flex items-center gap-3 text-small text-muted">
      <span>{t('step', { current, total })}</span>
      <span aria-hidden className="flex flex-auto gap-1">
        {Array.from({ length: total }, (_, index) => (
          <span
            key={index}
            className={cn('h-0.75 flex-1 rounded-full', index < current ? 'bg-fg' : 'bg-border')}
          />
        ))}
      </span>
    </div>
  );
}
