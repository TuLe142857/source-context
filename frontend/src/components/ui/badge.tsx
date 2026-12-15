import * as React from 'react';
import { cn } from '@/lib/utils';
import { StatusDot, type StatusTone } from './status-dot';

type BadgeProps = React.ComponentProps<'span'> & {
  /** Status colour; renders a dot before the label. */
  tone?: StatusTone;
};

/** DESIGN.md §6 Badge: 22px high, round, bordered; dot + label; for status only. */
function Badge({ className, tone, children, ...props }: BadgeProps) {
  return (
    <span
      data-slot="badge"
      className={cn(
        'inline-flex h-5.5 w-fit shrink-0 items-center gap-1.5 rounded-full border bg-surface px-2 text-small whitespace-nowrap',
        className
      )}
      {...props}
    >
      {tone && <StatusDot tone={tone} />}
      {children}
    </span>
  );
}

export { Badge, type BadgeProps };
