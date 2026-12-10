import { Link, useMatches } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import type { Crumb, RouteHandle } from '@/app/routeHandle';
import { cn } from '@/lib/utils';

/**
 * `source-context / Workspace / <name>` or `source-context / Settings / <page>`, built from the
 * `handle.crumb` of the matched routes. The last item is the current page; below 768px only it
 * is shown (DESIGN.md §5).
 */
export function Breadcrumbs() {
  const { t } = useTranslation();
  const crumbs: Crumb[] = useMatches().flatMap((match) => {
    const handle = match.handle as RouteHandle | undefined;
    return handle?.crumb ? [handle.crumb(match.params)] : [];
  });

  return (
    <nav aria-label={t('nav.breadcrumb')} className="-ml-3 min-w-0 flex-1">
      <ol className="flex min-w-0 items-center gap-2">
        {crumbs.map((crumb, index) => {
          const last = index === crumbs.length - 1;
          const label = crumb.labelKey ? t(crumb.labelKey) : crumb.label;
          return (
            <li
              key={crumb.to ?? index}
              className={cn('flex min-w-0 items-center gap-2', !last && 'max-md:hidden')}
            >
              <span aria-hidden className="text-border">
                /
              </span>
              {last || !crumb.to ? (
                <span aria-current={last ? 'page' : undefined} className="truncate font-medium">
                  {label}
                </span>
              ) : (
                <Link to={crumb.to} className="truncate text-muted no-underline hover:text-fg">
                  {label}
                </Link>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
