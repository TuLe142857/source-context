import { useEffect, useRef, useState } from 'react';
import { KeyRound, PanelLeftClose, PanelLeftOpen, UserRound } from 'lucide-react';
import { Outlet } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { GitHubIcon } from '@/components/patterns/GitHubIcon';
import { PageContainer } from '@/components/patterns/PageContainer';
import { SidebarLink } from '@/components/patterns/SidebarLink';
import { IconButton } from '@/components/ui/icon-button';
import { DESKTOP_QUERY, useMediaQuery } from '@/lib/useMediaQuery';
import { cn } from '@/lib/utils';

/** Desktop only: whether the sidebar is collapsed to the icon rail. */
export const SIDEBAR_STORAGE_KEY = 'sc-settings-sidebar';

function readCollapsed(): boolean {
  try {
    return localStorage.getItem(SIDEBAR_STORAGE_KEY) === 'collapsed';
  } catch {
    return false;
  }
}

function writeCollapsed(collapsed: boolean): void {
  try {
    localStorage.setItem(SIDEBAR_STORAGE_KEY, collapsed ? 'collapsed' : 'expanded');
  } catch {
    // Storage blocked: the choice lasts for this page only.
  }
}

/**
 * Settings pages: sidebar at the left edge of the window with a full-height divider, sticky
 * under the header, never wrapping above the content; the content keeps the centred column
 * (PageContainer) in the space that is left.
 * - ≥1024px: 220px, or a 40px icon rail when collapsed (saved in localStorage).
 * - <1024px: icon rail; the toggle opens the full sidebar as an overlay with a backdrop that
 *   closes on a pick, an outside click or Esc.
 */
export function SettingsLayout() {
  const { t } = useTranslation();
  const desktop = useMediaQuery(DESKTOP_QUERY);
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const [overlayOpen, setOverlayOpen] = useState(false);
  const toggleRef = useRef<HTMLButtonElement>(null);

  const showOverlay = !desktop && overlayOpen;
  const expanded = desktop && !collapsed;
  const open = desktop ? expanded : showOverlay;

  const closeOverlay = () => {
    setOverlayOpen(false);
    toggleRef.current?.focus();
  };

  const toggle = () => {
    if (desktop) {
      writeCollapsed(!collapsed);
      setCollapsed(!collapsed);
    } else {
      setOverlayOpen((value) => !value);
    }
  };

  useEffect(() => {
    if (!showOverlay) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setOverlayOpen(false);
        toggleRef.current?.focus();
      }
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [showOverlay]);

  const toggleLabel = open ? t('sidebar.collapse') : t('sidebar.expand');
  const links = (showLabel: boolean, onNavigate?: () => void) => (
    <>
      <SidebarLink
        to="/settings/account"
        icon={<UserRound aria-hidden />}
        label={t('nav.account')}
        showLabel={showLabel}
        onNavigate={onNavigate}
      />
      <SidebarLink
        to="/settings/tokens"
        icon={<KeyRound aria-hidden />}
        label={t('nav.tokens')}
        showLabel={showLabel}
        onNavigate={onNavigate}
      />
      <SidebarLink
        to="/settings/github"
        icon={<GitHubIcon />}
        label={t('nav.github')}
        showLabel={showLabel}
        onNavigate={onNavigate}
      />
    </>
  );

  return (
    <div className="flex w-full flex-1">
      <aside
        className={cn(
          'flex-none border-r pt-10 pb-16 max-lg:pt-6 max-lg:pb-12',
          expanded ? 'px-4' : 'px-3 max-lg:px-2'
        )}
      >
        <nav
          aria-label={t('nav.settings')}
          className={cn(
            'sticky top-[calc(var(--header-height)+24px)] flex flex-col gap-0.5',
            expanded ? 'w-sidebar' : 'w-rail',
            showOverlay ? 'z-21' : 'z-1'
          )}
        >
          <div
            className={cn(
              'mb-1.5 flex min-h-8 items-center justify-between gap-2',
              expanded && 'pl-2.5'
            )}
          >
            {expanded && <span className="text-small text-muted">{t('nav.settings')}</span>}
            <IconButton
              ref={toggleRef}
              aria-label={toggleLabel}
              aria-expanded={open}
              onClick={toggle}
            >
              {open ? <PanelLeftClose aria-hidden /> : <PanelLeftOpen aria-hidden />}
            </IconButton>
          </div>
          {links(expanded)}

          {showOverlay && (
            <>
              <div aria-hidden className="fixed inset-0 z-20 bg-backdrop" onClick={closeOverlay} />
              <div className="absolute -top-2 -left-2 z-21 flex w-62 flex-col gap-0.5 rounded-card border bg-surface p-2 shadow-menu">
                <div className="mb-1.5 flex min-h-8 items-center justify-between gap-2 pl-2.5">
                  <span className="text-small text-muted">{t('nav.settings')}</span>
                  <IconButton aria-label={toggleLabel} aria-expanded onClick={closeOverlay}>
                    <PanelLeftClose aria-hidden />
                  </IconButton>
                </div>
                {links(true, () => setOverlayOpen(false))}
              </div>
            </>
          )}
        </nav>
      </aside>
      <main className="min-w-0 flex-1">
        <PageContainer>
          <Outlet />
        </PageContainer>
      </main>
    </div>
  );
}
