import type { ReactNode } from 'react';
import { cn } from '@/lib/utils';

/** DESIGN.md §6 Danger zone: `--err` border on `--err-subtle`; owner only; one solid danger button. */
export function DangerZone({
  title,
  description,
  action,
  className,
}: {
  title: string;
  description?: string;
  action: ReactNode;
  className?: string;
}) {
  return (
    <section
      className={cn(
        'flex flex-wrap items-center justify-between gap-3 rounded-table border border-err bg-err-subtle px-4 py-3.5',
        className
      )}
    >
      <div className="min-w-0">
        <h3 className="font-semibold">{title}</h3>
        {description && <p className="text-muted">{description}</p>}
      </div>
      {action}
    </section>
  );
}
