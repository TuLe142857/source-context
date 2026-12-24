import type { ComponentProps } from 'react';
import { cn } from '@/lib/utils';

/** Underlined inline action inside a sentence ("Change email", "Resend code"). */
export function TextButton({ className, type = 'button', ...props }: ComponentProps<'button'>) {
  return (
    <button
      type={type}
      className={cn(
        'cursor-pointer underline underline-offset-3 disabled:cursor-default disabled:text-muted disabled:no-underline',
        className
      )}
      {...props}
    />
  );
}
