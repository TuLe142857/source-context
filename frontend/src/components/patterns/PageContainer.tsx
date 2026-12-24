import type { ReactNode } from 'react';
import { cn } from '@/lib/utils';

/** DESIGN.md §5 content area: max 1120px, centred; 40/24/64 padding (24/16/48 below 1024px). */
export function PageContainer({
  children,
  className,
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        'mx-auto flex w-full max-w-content flex-col gap-6 px-6 pt-10 pb-16 max-lg:px-4 max-lg:pt-6 max-lg:pb-12',
        className
      )}
    >
      {children}
    </div>
  );
}
