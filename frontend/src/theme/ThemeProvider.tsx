import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useState,
  useSyncExternalStore,
  type ReactNode,
} from 'react';
import { ThemeContext, type ThemeContextValue } from './ThemeContext';
import {
  THEME_STORAGE_KEY,
  applyTheme,
  getSystemPrefersDark,
  parseThemePreference,
  readStoredThemePreference,
  resolveTheme,
  subscribeSystemPrefersDark,
  writeStoredThemePreference,
  type ThemePreference,
} from './theme';

/**
 * Light / dark / system theme. The choice is kept in localStorage only (never on the server).
 * The inline script in index.html applies it before the first paint; this provider keeps it in
 * sync afterwards: OS changes while on `system`, and changes made in other tabs.
 */
export function ThemeProvider({ children }: { children: ReactNode }) {
  const [preference, setPreferenceState] = useState<ThemePreference>(readStoredThemePreference);
  const systemPrefersDark = useSyncExternalStore(
    subscribeSystemPrefersDark,
    getSystemPrefersDark,
    () => false
  );
  const resolvedTheme = resolveTheme(preference, systemPrefersDark);

  useLayoutEffect(() => {
    applyTheme(resolvedTheme);
  }, [resolvedTheme]);

  useEffect(() => {
    const onStorage = (event: StorageEvent) => {
      if (event.key === THEME_STORAGE_KEY) {
        setPreferenceState(parseThemePreference(event.newValue));
      }
    };
    window.addEventListener('storage', onStorage);
    return () => window.removeEventListener('storage', onStorage);
  }, []);

  const setPreference = useCallback((next: ThemePreference) => {
    writeStoredThemePreference(next);
    setPreferenceState(next);
  }, []);

  const value = useMemo<ThemeContextValue>(
    () => ({ preference, resolvedTheme, setPreference }),
    [preference, resolvedTheme, setPreference]
  );

  return <ThemeContext value={value}>{children}</ThemeContext>;
}
