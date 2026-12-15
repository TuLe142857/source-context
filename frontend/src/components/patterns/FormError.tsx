import { CircleAlert } from 'lucide-react';

/** A form-level error that belongs to no single field (e.g. network failure), above the submit. */
export function FormError({ children }: { children: string | null | undefined }) {
  if (!children) return null;
  return (
    <p role="alert" className="flex items-start gap-2 text-small text-err">
      <CircleAlert aria-hidden className="mt-0.5 size-3.5 flex-none" />
      {children}
    </p>
  );
}
