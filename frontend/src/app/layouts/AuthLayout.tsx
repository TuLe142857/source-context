import type { ReactNode } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Banner } from '@/components/patterns/Banner';
import { Logo } from '@/components/patterns/Logo';
import { LanguageToggle } from '@/i18n/LanguageToggle';
import { cn } from '@/lib/utils';
import { ThemeToggle } from '@/theme/ThemeToggle';

/** Location state set by lib/session.ts when the session could not be refreshed. */
interface AuthLocationState {
  sessionExpired?: boolean;
}

/**
 * Sign in / register / forgot password (canvas: Login): logo top-left, theme and language
 * top-right, one centred column (380px, 400px for the longer forms). No app header.
 */
export function AuthLayout({
  children,
  width = 'sm',
}: {
  children: ReactNode;
  width?: 'sm' | 'md';
}) {
  const { t } = useTranslation();
  const location = useLocation();
  const sessionExpired = (location.state as AuthLocationState | null)?.sessionExpired === true;

  return (
    <div className="flex min-h-screen flex-col">
      <header className="flex flex-wrap items-center justify-between gap-3 px-6 py-4 max-lg:px-4">
        <Link to="/login" className="text-fg no-underline">
          <Logo />
        </Link>
        <div className="flex items-center gap-2">
          <ThemeToggle />
          <LanguageToggle />
        </div>
      </header>
      <main className="flex flex-1 items-center justify-center px-4 pt-10 pb-24">
        <div
          className={cn('flex w-full flex-col gap-7', width === 'sm' ? 'max-w-95' : 'max-w-100')}
        >
          {sessionExpired && <Banner tone="warn">{t('session.expired')}</Banner>}
          {children}
        </div>
      </main>
    </div>
  );
}
