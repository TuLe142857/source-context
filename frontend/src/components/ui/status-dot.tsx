import { cn } from '@/lib/utils';

/** Colour of a status. Status is never colour alone: always render a text label next to the dot. */
export type StatusTone = 'ok' | 'accent' | 'warn' | 'err' | 'none';

const toneClass: Record<StatusTone, string> = {
  ok: 'bg-ok',
  accent: 'bg-accent',
  warn: 'bg-warn',
  err: 'bg-err',
  none: 'border border-muted',
};

function StatusDot({ tone, className }: { tone: StatusTone; className?: string }) {
  return (
    <span
      aria-hidden
      data-slot="status-dot"
      className={cn('inline-block size-2 flex-none rounded-full', toneClass[tone], className)}
    />
  );
}

export { StatusDot };
