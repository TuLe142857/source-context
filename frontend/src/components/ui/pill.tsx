import * as React from 'react';
import { cn } from '@/lib/utils';

/** DESIGN.md §6 Pill: branch names, roles, "default". */
function Pill({ className, ...props }: React.ComponentProps<'span'>) {
  return (
    <span
      data-slot="pill"
      className={cn(
        'inline-block rounded-chip border px-2 py-px text-small whitespace-nowrap',
        className
      )}
      {...props}
    />
  );
}

export { Pill };
