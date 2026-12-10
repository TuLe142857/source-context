import * as React from 'react';
import { cva, type VariantProps } from 'class-variance-authority';
import { Slot } from 'radix-ui';
import { cn } from '@/lib/utils';

/** DESIGN.md §6 Button. `secondary` is the default; `danger` only for the final destructive action. */
const buttonVariants = cva(
  "inline-flex shrink-0 cursor-pointer items-center justify-center rounded-control border text-body font-medium whitespace-nowrap transition-colors select-none disabled:cursor-not-allowed disabled:opacity-45 [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4",
  {
    variants: {
      variant: {
        secondary:
          'border-border bg-surface text-fg enabled:hover:bg-subtle aria-expanded:bg-subtle',
        primary: 'border-fg bg-fg text-bg enabled:hover:opacity-85',
        danger: 'border-err bg-err text-surface',
        ghost:
          'border-transparent bg-transparent text-fg enabled:hover:bg-subtle aria-expanded:bg-subtle',
        'text-danger': 'border-border bg-surface text-err enabled:hover:bg-subtle',
      },
      size: {
        default: 'h-10 gap-2 px-4',
        sm: "h-8 gap-1.5 px-2.5 [&_svg:not([class*='size-'])]:size-3.5",
        icon: 'size-8',
        'icon-sm': 'size-7',
      },
    },
    defaultVariants: {
      variant: 'secondary',
      size: 'default',
    },
  }
);

type ButtonProps = React.ComponentProps<'button'> &
  VariantProps<typeof buttonVariants> & {
    asChild?: boolean;
  };

function Button({
  className,
  variant = 'secondary',
  size = 'default',
  asChild = false,
  type,
  ...props
}: ButtonProps) {
  const Comp = asChild ? Slot.Root : 'button';
  return (
    <Comp
      data-slot="button"
      data-variant={variant}
      data-size={size}
      type={asChild ? type : (type ?? 'button')}
      className={cn(buttonVariants({ variant, size, className }))}
      {...props}
    />
  );
}

export { Button, buttonVariants, type ButtonProps };
