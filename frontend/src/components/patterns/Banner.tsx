import type { ReactNode } from 'react';
import { CircleAlert, CircleCheck, Info, TriangleAlert, XIcon } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { IconButton } from '@/components/ui/icon-button';
import { cn } from '@/lib/utils';

type BannerTone = 'info' | 'ok' | 'warn' | 'err' | 'neutral';

const toneClass: Record<BannerTone, { box: string; icon: string; Icon: typeof Info }> = {
  info: { box: 'border-accent', icon: 'text-accent', Icon: Info },
  ok: { box: 'border-ok', icon: 'text-ok', Icon: CircleCheck },
  warn: { box: 'border-warn', icon: 'text-warn', Icon: TriangleAlert },
  err: { box: 'border-err', icon: 'text-err', Icon: CircleAlert },
  neutral: { box: 'border-border', icon: 'text-warn', Icon: TriangleAlert },
};

/** DESIGN.md §6 Banner: full-width bordered box in the status colour; icon, text, actions, ✕. */
export function Banner({
  tone = 'info',
  children,
  actions,
  onDismiss,
  icon,
  className,
}: {
  tone?: BannerTone;
  children: ReactNode;
  actions?: ReactNode;
  onDismiss?: () => void;
  icon?: ReactNode;
  className?: string;
}) {
  const { t } = useTranslation();
  const { box, icon: iconClass, Icon } = toneClass[tone];
  return (
    <div
      role={tone === 'err' ? 'alert' : 'status'}
      className={cn(
        'flex items-start gap-3 rounded-table border bg-surface px-3.5 py-2.5',
        box,
        className
      )}
    >
      <span className={cn('mt-0.5 flex-none', iconClass)}>
        {icon ?? <Icon aria-hidden className="size-4" />}
      </span>
      <div className="min-w-0 flex-1 self-center">{children}</div>
      {actions && <div className="flex flex-none items-center gap-2">{actions}</div>}
      {onDismiss && (
        <IconButton aria-label={t('actions.close')} size="sm" onClick={onDismiss}>
          <XIcon />
        </IconButton>
      )}
    </div>
  );
}
