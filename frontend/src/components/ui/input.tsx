import * as React from 'react';
import { cn } from '@/lib/utils';

/** Shared by Input, Textarea and SelectTrigger. Mark errors with `aria-invalid`. */
export const fieldClass =
  'w-full min-w-0 rounded-control border bg-surface px-3 text-body text-fg transition-colors outline-none placeholder:text-muted focus:border-fg focus:ring-3 focus:ring-subtle focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-45 aria-invalid:border-err';

/** DESIGN.md §6 Input: 40px high, radius 6; focus = `--fg` border + 3px `--subtle` ring. */
function Input({ className, type, ...props }: React.ComponentProps<'input'>) {
  return (
    <input type={type} data-slot="input" className={cn(fieldClass, 'h-10', className)} {...props} />
  );
}

export { Input };
