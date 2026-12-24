import { NavLink } from 'react-router-dom';
import { cn } from '@/lib/utils';

export interface TabNavItem {
  to: string;
  label: string;
  count?: number;
}

/** Tabs as links, one route per tab (DESIGN.md §5 Workspace tabs). */
export function TabNav({ label, items }: { label: string; items: readonly TabNavItem[] }) {
  return (
    <nav aria-label={label} className="flex flex-wrap gap-1 border-b">
      {items.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          className={({ isActive }) =>
            cn(
              '-mb-px inline-flex h-10 items-center gap-1.5 border-b-2 px-3 whitespace-nowrap no-underline transition-colors',
              isActive
                ? 'border-fg font-semibold text-fg'
                : 'border-transparent text-muted hover:text-fg'
            )
          }
        >
          {item.label}
          {item.count !== undefined && <span className="font-normal text-muted">{item.count}</span>}
        </NavLink>
      ))}
    </nav>
  );
}
