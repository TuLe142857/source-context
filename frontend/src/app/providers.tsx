import { Suspense, type ReactNode } from 'react';
import { QueryClientProvider } from '@tanstack/react-query';
import { ReactQueryDevtools } from '@tanstack/react-query-devtools';
import { I18nextProvider } from 'react-i18next';
import { Toaster } from '@/components/ui/sonner';
import i18n from '@/i18n';
import { queryClient } from '@/lib/queryClient';
import { ThemeProvider } from '@/theme/ThemeProvider';

/** App-wide providers. Suspense covers i18n namespaces that load on demand. */
export function AppProviders({ children }: { children: ReactNode }) {
  return (
    <I18nextProvider i18n={i18n}>
      <ThemeProvider>
        <QueryClientProvider client={queryClient}>
          <Suspense fallback={null}>{children}</Suspense>
          <Toaster />
          {/* Inspect the query cache (e.g. ['auth', 'me']) in development; not in production builds. */}
          {import.meta.env.DEV && <ReactQueryDevtools buttonPosition="bottom-left" />}
        </QueryClientProvider>
      </ThemeProvider>
    </I18nextProvider>
  );
}
