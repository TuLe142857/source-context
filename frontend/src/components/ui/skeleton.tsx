import * as React from 'react';
import { cn } from '@/lib/utils';

/** `--subtle` bar matching the final layout. Show it only after 300ms (DESIGN.md §6). */
function Skeleton({ className, ...props }: React.ComponentProps<'div'>) {
  return (
    <div
      aria-hidden
      data-slot="skeleton"
      className={cn('h-2.5 animate-pulse rounded-chip bg-subtle', className)}
      {...props}
    />
  );
}

export { Skeleton };
