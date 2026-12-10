import { KeyRound, LogOut, Monitor, Moon, Sun, UserRound } from 'lucide-react';
import { Link, useNavigate } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import type { UserResponse } from '@/api/types/auth';
import { logoutApi } from '@/api/auth.api';
import { GitHubIcon } from '@/components/patterns/GitHubIcon';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuRadioGroup,
  DropdownMenuSegmentItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import { StatusDot } from '@/components/ui/status-dot';
import { useCurrentUser } from '@/features/auth/useCurrentUser';
import { isLanguage } from '@/i18n/config';
import { useLanguage } from '@/i18n/useLanguage';
import { parseThemePreference } from '@/theme/theme';
import { useTheme } from '@/theme/useTheme';

function initials(user: UserResponse): string {
  const source = user.full_name?.trim() || user.username;
  const words = source.split(/\s+/).filter(Boolean);
  const letters =
    words.length > 1 ? `${words[0][0]}${words[words.length - 1][0]}` : source.slice(0, 2);
  return letters.toUpperCase();
}

/**
 * Avatar menu (requirements §6.3): who is signed in, Account · Tokens · GitHub App, theme and
 * language, sign out. Radix closes it on a second click, outside click or Esc.
 */
export function UserMenu() {
  const { t } = useTranslation();
  const user = useCurrentUser();
  const { preference, setPreference } = useTheme();
  const { language, setLanguage } = useLanguage();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const githubConnected = user.github_installation_id != null;

  const signOut = async () => {
    await logoutApi();
    // Leave the protected pages first, then drop their cached queries.
    await Promise.resolve(navigate('/login', { replace: true }));
    queryClient.clear();
  };

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        aria-label={t('userMenu.label')}
        className="inline-flex size-9 flex-none cursor-pointer items-center justify-center rounded-full border bg-subtle text-small font-semibold aria-expanded:border-fg"
      >
        {initials(user)}
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-70 max-w-[calc(100vw-1rem)]">
        <div className="min-w-0 px-2.5 pt-2 pb-1.5">
          <p className="truncate font-semibold">{user.full_name || user.username}</p>
          <p className="truncate text-small text-muted">{user.email}</p>
        </div>
        <DropdownMenuSeparator />
        <DropdownMenuItem asChild>
          <Link to="/settings/account">
            <UserRound aria-hidden />
            {t('nav.account')}
          </Link>
        </DropdownMenuItem>
        <DropdownMenuItem asChild>
          <Link to="/settings/tokens">
            <KeyRound aria-hidden />
            {t('nav.tokens')}
          </Link>
        </DropdownMenuItem>
        <DropdownMenuItem asChild>
          <Link to="/settings/github">
            <GitHubIcon size={15} className="text-muted" />
            {t('nav.github')}
            <span className="ml-auto inline-flex items-center gap-1.5 text-small text-muted">
              <StatusDot tone={githubConnected ? 'ok' : 'none'} />
              {githubConnected ? t('userMenu.githubConnected') : t('userMenu.githubDisconnected')}
            </span>
          </Link>
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <div className="flex items-center justify-between gap-3 py-1 pr-1 pl-2.5">
          <span className="text-muted">{t('theme.label')}</span>
          <DropdownMenuRadioGroup
            aria-label={t('theme.label')}
            value={preference}
            onValueChange={(value) => setPreference(parseThemePreference(value))}
            className="flex gap-0.5 rounded-[7px] border p-0.5"
          >
            <DropdownMenuSegmentItem value="light" aria-label={t('theme.light')}>
              <Sun aria-hidden />
            </DropdownMenuSegmentItem>
            <DropdownMenuSegmentItem value="dark" aria-label={t('theme.dark')}>
              <Moon aria-hidden />
            </DropdownMenuSegmentItem>
            <DropdownMenuSegmentItem value="system" aria-label={t('theme.system')}>
              <Monitor aria-hidden />
            </DropdownMenuSegmentItem>
          </DropdownMenuRadioGroup>
        </div>
        <div className="flex items-center justify-between gap-3 py-1 pr-1 pl-2.5">
          <span className="text-muted">{t('language.label')}</span>
          <DropdownMenuRadioGroup
            aria-label={t('language.label')}
            value={language}
            onValueChange={(value) => {
              if (isLanguage(value)) setLanguage(value);
            }}
            className="flex gap-0.5 rounded-[7px] border p-0.5"
          >
            <DropdownMenuSegmentItem value="vi" aria-label={t('language.vi')}>
              VI
            </DropdownMenuSegmentItem>
            <DropdownMenuSegmentItem value="en" aria-label={t('language.en')}>
              EN
            </DropdownMenuSegmentItem>
          </DropdownMenuRadioGroup>
        </div>
        <DropdownMenuSeparator />
        <DropdownMenuItem variant="danger" onSelect={() => void signOut()}>
          <LogOut aria-hidden />
          {t('userMenu.signOut')}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
