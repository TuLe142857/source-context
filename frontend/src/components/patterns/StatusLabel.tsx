import type { ReactNode } from 'react';
import { StatusDot, type StatusTone } from '@/components/ui/status-dot';
import { cn } from '@/lib/utils';

/** Dot + text, for status outside a badge (table cells, project rows). Never colour alone. */
export function StatusLabel({
  tone,
  children,
  className,
}: {
  tone: StatusTone;
  children: ReactNode;
  className?: string;
}) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-2 whitespace-nowrap',
        tone === 'none' && 'text-muted',
        className
      )}
    >
      <StatusDot tone={tone} />
      {children}
    </span>
  );
}
