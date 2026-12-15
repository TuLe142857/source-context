import type { ReactNode } from 'react';
import { cn } from '@/lib/utils';

/** DESIGN.md §6 Empty state: dashed border, round icon on `--subtle`, one title, one sentence, ≤1 action. */
export function EmptyState({
  icon,
  title,
  description,
  action,
  className,
}: {
  icon: ReactNode;
  title: string;
  description?: string;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        'flex flex-col items-center gap-2 rounded-card border border-dashed bg-surface px-6 py-10 text-center',
        className
      )}
    >
      <span className="mb-1 inline-flex size-11 items-center justify-center rounded-full bg-subtle text-muted [&_svg:not([class*='size-'])]:size-5">
        {icon}
      </span>
      <p className="font-semibold">{title}</p>
      {description && <p className="max-w-md text-muted">{description}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}
