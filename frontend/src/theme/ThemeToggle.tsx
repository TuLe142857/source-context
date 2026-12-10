import { Monitor, Moon, Sun } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { SegmentedControl, type SegmentedOption } from '@/components/patterns/SegmentedControl';
import type { ThemePreference } from './theme';
import { useTheme } from './useTheme';

/** Light / dark / system picker, shown in the avatar menu and on the auth pages. */
export function ThemeToggle({ className }: { className?: string }) {
  const { t } = useTranslation();
  const { preference, setPreference } = useTheme();

  const options: SegmentedOption<ThemePreference>[] = [
    { value: 'light', label: t('theme.light'), icon: <Sun aria-hidden size={14} /> },
    { value: 'dark', label: t('theme.dark'), icon: <Moon aria-hidden size={14} /> },
    { value: 'system', label: t('theme.system'), icon: <Monitor aria-hidden size={14} /> },
  ];

  return (
    <SegmentedControl
      label={t('theme.label')}
      options={options}
      value={preference}
      onChange={setPreference}
      className={className}
    />
  );
}
