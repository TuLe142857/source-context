import type { ReactNode } from 'react';
import { cn } from '@/lib/utils';

export interface SegmentedOption<T extends string> {
  value: T;
  /** Accessible name; also the visible text when there is no icon. */
  label: string;
  /** Short visible text instead of `label` (e.g. "VI"); `label` stays the accessible name. */
  short?: string;
  icon?: ReactNode;
}

interface SegmentedControlProps<T extends string> {
  /** Accessible name of the group. */
  label: string;
  options: readonly SegmentedOption<T>[];
  value: T;
  onChange: (value: T) => void;
  /** `sm`: 28px (theme, language); `md`: 32px text buttons (list filters). */
  size?: 'sm' | 'md';
  className?: string;
}

/**
 * A small group of toggle buttons for one choice from 2–3 options (theme, language).
 * Reference: avatar menu and auth pages on the canvas.
 */
export function SegmentedControl<T extends string>({
  label,
  options,
  value,
  onChange,
  size = 'sm',
  className,
}: SegmentedControlProps<T>) {
  return (
    <div
      role="group"
      aria-label={label}
      className={cn('inline-flex gap-0.5 rounded-table border p-0.75', className)}
    >
      {options.map((option) => {
        const selected = option.value === value;
        const iconOnly = option.icon !== undefined;
        return (
          <button
            key={option.value}
            type="button"
            aria-pressed={selected}
            aria-label={iconOnly || option.short ? option.label : undefined}
            title={iconOnly ? option.label : undefined}
            onClick={() => onChange(option.value)}
            className={cn(
              'inline-flex cursor-pointer items-center justify-center rounded-[5px] text-muted transition-colors hover:text-fg',
              size === 'sm' ? 'h-7' : 'h-8',
              iconOnly
                ? size === 'sm'
                  ? 'w-7'
                  : 'w-8'
                : size === 'sm'
                  ? 'px-2 text-small font-semibold'
                  : 'px-3',
              selected && 'bg-subtle text-fg'
            )}
          >
            {option.icon ?? option.short ?? option.label}
          </button>
        );
      })}
    </div>
  );
}
