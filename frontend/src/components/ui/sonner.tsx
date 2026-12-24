import { Toaster as Sonner, type ToasterProps } from 'sonner';
import { CircleAlert, CircleCheck, Info, Loader2, TriangleAlert } from 'lucide-react';
import { useTheme } from '@/theme/useTheme';

/**
 * DESIGN.md §6 Toast: bottom-right, at most 3, 360px wide, 3px left border in the status colour.
 * Success and info hide after 4s; errors should stay (pass `duration: Infinity`; the toast helper
 * of Phase 3 does it).
 */
function Toaster(props: ToasterProps) {
  const { resolvedTheme } = useTheme();
  return (
    <Sonner
      theme={resolvedTheme}
      position="bottom-right"
      visibleToasts={3}
      duration={4000}
      icons={{
        success: <CircleCheck aria-hidden className="size-4 text-ok" />,
        info: <Info aria-hidden className="size-4 text-accent" />,
        warning: <TriangleAlert aria-hidden className="size-4 text-warn" />,
        error: <CircleAlert aria-hidden className="size-4 text-err" />,
        loading: <Loader2 aria-hidden className="size-4 animate-spin text-muted" />,
      }}
      toastOptions={{
        unstyled: true,
        classNames: {
          toast:
            'flex w-90 max-w-[calc(100vw-2rem)] items-start gap-3 rounded-table border border-l-3 bg-surface px-3.5 py-3 font-sans text-body text-fg shadow-toast',
          title: 'font-semibold',
          description: 'text-muted',
          icon: 'mt-0.5 flex-none',
          success: 'border-l-ok',
          info: 'border-l-accent',
          warning: 'border-l-warn',
          error: 'border-l-err',
          actionButton:
            'ml-auto h-8 shrink-0 cursor-pointer rounded-control border border-fg bg-fg px-2.5 font-medium text-bg',
          cancelButton:
            'h-8 shrink-0 cursor-pointer rounded-control border bg-surface px-2.5 font-medium text-fg',
        },
      }}
      {...props}
    />
  );
}

export { Toaster };
