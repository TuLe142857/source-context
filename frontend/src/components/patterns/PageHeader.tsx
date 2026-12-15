import type { ReactNode } from 'react';

/** Page title (the one H1), optional description and meta line, actions on the right. */
export function PageHeader({
  title,
  description,
  meta,
  actions,
}: {
  title: ReactNode;
  description?: ReactNode;
  meta?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        <h1 className="text-h1 break-words">{title}</h1>
        {description && <p className="mt-1.5 max-w-150 text-muted">{description}</p>}
        {meta && <div className="mt-2 text-small text-muted">{meta}</div>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}
