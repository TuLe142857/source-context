import * as React from 'react';
import { cn } from '@/lib/utils';

type IconButtonProps = Omit<React.ComponentProps<'button'>, 'aria-label'> & {
  /** Required: an icon-only control has no other accessible name. Also used as the tooltip. */
  'aria-label': string;
  size?: 'default' | 'sm';
};

/** DESIGN.md §6 Icon button: 32px (or 28px) square, muted icon, `--subtle` on hover. */
function IconButton({
  className,
  size = 'default',
  type = 'button',
  title,
  ...props
}: IconButtonProps) {
  return (
    <button
      data-slot="icon-button"
      type={type}
      title={title ?? props['aria-label']}
      className={cn(
        "inline-flex shrink-0 cursor-pointer items-center justify-center rounded-control text-muted transition-colors enabled:hover:bg-subtle enabled:hover:text-fg disabled:cursor-not-allowed disabled:opacity-45 aria-expanded:bg-subtle aria-expanded:text-fg [&_svg]:pointer-events-none [&_svg:not([class*='size-'])]:size-[15px]",
        size === 'default' ? 'size-8' : 'size-7',
        className
      )}
      {...props}
    />
  );
}

export { IconButton, type IconButtonProps };
