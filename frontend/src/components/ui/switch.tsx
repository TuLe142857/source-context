import * as React from 'react';
import { Switch as SwitchPrimitive } from 'radix-ui';
import { cn } from '@/lib/utils';

/** DESIGN.md §6 Switch: 34×20; on = `--fg` track, off = `--subtle` track + border. */
function Switch({ className, ...props }: React.ComponentProps<typeof SwitchPrimitive.Root>) {
  return (
    <SwitchPrimitive.Root
      data-slot="switch"
      className={cn(
        'group inline-flex h-5 w-8.5 shrink-0 cursor-pointer items-center rounded-full border p-0.5 transition-colors disabled:cursor-not-allowed disabled:opacity-45 data-checked:border-fg data-checked:bg-fg data-unchecked:bg-subtle',
        className
      )}
      {...props}
    >
      <SwitchPrimitive.Thumb
        data-slot="switch-thumb"
        className="block size-3.5 rounded-full bg-muted transition-transform group-data-checked:translate-x-3.5 group-data-checked:bg-bg"
      />
    </SwitchPrimitive.Root>
  );
}

export { Switch };
