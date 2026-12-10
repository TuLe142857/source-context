import type { ReactNode } from 'react';
import { NavLink } from 'react-router-dom';

/**
 * Settings sidebar item (canvas: Foundations · Sidebar): icon + label, or icon only in the 40px
 * rail, where the label becomes the accessible name and tooltip.
 */
export function SidebarLink({
  to,
  icon,
  label,
  showLabel,
  onNavigate,
}: {
  to: string;
  icon: ReactNode;
  label: string;
  showLabel: boolean;
  onNavigate?: () => void;
}) {
  return (
    <NavLink
      to={to}
      aria-label={showLabel ? undefined : label}
      title={showLabel ? undefined : label}
      onClick={onNavigate}
      className="flex h-9 items-center gap-2.5 overflow-hidden rounded-control px-2.5 whitespace-nowrap text-muted no-underline hover:bg-subtle hover:text-fg aria-[current=page]:bg-subtle aria-[current=page]:font-semibold aria-[current=page]:text-fg [&_svg]:size-4 [&_svg]:flex-none"
    >
      {icon}
      {showLabel && <span className="truncate">{label}</span>}
    </NavLink>
  );
}
