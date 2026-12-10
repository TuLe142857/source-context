import type { ComponentProps } from 'react';
import { Input } from '@/components/ui/input';
import { cn } from '@/lib/utils';

/** DESIGN.md §6 Number with unit: the unit (`days` / `ngày`) is fixed inside on the right. */
export function InputWithUnit({
  unit,
  className,
  ...props
}: ComponentProps<typeof Input> & { unit: string }) {
  return (
    <div className={cn('relative', className)}>
      <Input className="pr-16" {...props} />
      <span
        aria-hidden
        className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 text-muted"
      >
        {unit}
      </span>
    </div>
  );
}
