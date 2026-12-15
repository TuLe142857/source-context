import { Skeleton } from '@/components/ui/skeleton';

/** Generic loading placeholder: a title and a few rows. Wrap it in <Delayed>. */
export function PageSkeleton() {
  return (
    <div aria-hidden className="flex flex-col gap-6">
      <div className="flex flex-col gap-2.5">
        <Skeleton className="h-5 w-56" />
        <Skeleton className="w-96 max-w-full" />
      </div>
      <div className="flex flex-col gap-3 rounded-table border bg-surface p-4">
        <Skeleton className="w-2/5" />
        <Skeleton className="w-3/4" />
        <Skeleton className="w-3/5" />
      </div>
    </div>
  );
}
