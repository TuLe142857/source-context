import { act, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import i18n from '@/i18n';
import { installMatchMedia, setSystemDark } from '@/test/matchMedia';
import { renderWithProviders } from '@/test/renderWithProviders';
import { THEME_STORAGE_KEY } from './theme';
import { ThemeToggle } from './ThemeToggle';

const html = document.documentElement;

describe('ThemeProvider', () => {
  beforeEach(async () => {
    installMatchMedia(false);
    await i18n.changeLanguage('en');
  });

  it('defaults to system and follows the OS', () => {
    installMatchMedia(true);
    renderWithProviders(<ThemeToggle />);

    expect(screen.getByRole('button', { name: 'System' })).toHaveAttribute('aria-pressed', 'true');
    expect(html).toHaveClass('dark');
  });

  it('switches with the OS while on system, without a reload', () => {
    renderWithProviders(<ThemeToggle />);
    expect(html).not.toHaveClass('dark');

    act(() => setSystemDark(true));
    expect(html).toHaveClass('dark');

    act(() => setSystemDark(false));
    expect(html).not.toHaveClass('dark');
  });

  it('saves an explicit choice in localStorage and ignores the OS afterwards', async () => {
    renderWithProviders(<ThemeToggle />);

    await userEvent.click(screen.getByRole('button', { name: 'Dark' }));

    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe('dark');
    expect(html).toHaveClass('dark');
    expect(html.style.colorScheme).toBe('dark');
    expect(screen.getByRole('button', { name: 'Dark' })).toHaveAttribute('aria-pressed', 'true');

    act(() => setSystemDark(false));
    expect(html).toHaveClass('dark');
  });

  it('restores the saved choice on start', () => {
    installMatchMedia(true);
    localStorage.setItem(THEME_STORAGE_KEY, 'light');

    renderWithProviders(<ThemeToggle />);

    expect(screen.getByRole('button', { name: 'Light' })).toHaveAttribute('aria-pressed', 'true');
    expect(html).not.toHaveClass('dark');
  });

  it('treats an unknown saved value as system', () => {
    installMatchMedia(true);
    localStorage.setItem(THEME_STORAGE_KEY, 'purple');

    renderWithProviders(<ThemeToggle />);

    expect(screen.getByRole('button', { name: 'System' })).toHaveAttribute('aria-pressed', 'true');
    expect(html).toHaveClass('dark');
  });

  it('follows a change made in another tab', () => {
    renderWithProviders(<ThemeToggle />);

    act(() => {
      window.dispatchEvent(
        new StorageEvent('storage', { key: THEME_STORAGE_KEY, newValue: 'dark' })
      );
    });

    expect(html).toHaveClass('dark');
    expect(screen.getByRole('button', { name: 'Dark' })).toHaveAttribute('aria-pressed', 'true');
  });
});
