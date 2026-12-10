import type { ReactNode } from 'react';
import { useLocation } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Banner } from '@/components/patterns/Banner';
import { Logo } from '@/components/patterns/Logo';
import { LanguageToggle } from '@/i18n/LanguageToggle';
import { ThemeToggle } from '@/theme/ThemeToggle';

/** Location state set by lib/session.ts when the session could not be refreshed. */
interface AuthLocationState {
  sessionExpired?: boolean;
}

/**
 * Sign in / register / forgot password (canvas: Login): logo top-left, theme and language
 * top-right, a 380px column in the middle. No app header.
 */
export function AuthLayout({
  title,
  subtitle,
  children,
  footer,
}: {
  title: string;
  subtitle?: string;
  children: ReactNode;
  footer?: ReactNode;
}) {
  const { t } = useTranslation();
  const location = useLocation();
  const sessionExpired = (location.state as AuthLocationState | null)?.sessionExpired === true;

  return (
    <div className="flex min-h-screen flex-col">
      <header className="flex flex-wrap items-center justify-between gap-3 px-6 py-4 max-lg:px-4">
        <Logo />
        <div className="flex items-center gap-2">
          <ThemeToggle />
          <LanguageToggle />
        </div>
      </header>
      <main className="flex flex-1 items-center justify-center px-4 pt-10 pb-24">
        <div className="flex w-full max-w-95 flex-col gap-7">
          {sessionExpired && <Banner tone="warn">{t('session.expired')}</Banner>}
          <div>
            <h1 className="text-h1">{title}</h1>
            {subtitle && <p className="mt-1.5 text-muted">{subtitle}</p>}
          </div>
          {children}
          {footer && <div className="text-center text-small text-muted">{footer}</div>}
        </div>
      </main>
    </div>
  );
}
