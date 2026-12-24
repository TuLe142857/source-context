import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import i18n from '@/i18n';
import { installMatchMedia } from '@/test/matchMedia';
import { renderWithProviders } from '@/test/renderWithProviders';
import { ThemeToggle } from '@/theme/ThemeToggle';
import { DEFAULT_LANGUAGE, LANGUAGE_STORAGE_KEY, readStoredLanguage } from './config';
import { LanguageToggle } from './LanguageToggle';

describe('language', () => {
  beforeEach(async () => {
    installMatchMedia(false);
    await i18n.changeLanguage('en');
    localStorage.clear();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('switches the UI language, <html lang> and the saved choice', async () => {
    renderWithProviders(
      <>
        <ThemeToggle />
        <LanguageToggle />
      </>
    );
    expect(screen.getByRole('group', { name: 'Theme' })).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Tiếng Việt' }));

    // The other namespaces of the new language load first, so the switch lands a tick later.
    expect(await screen.findByRole('group', { name: 'Giao diện' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Tiếng Việt' })).toHaveAttribute(
      'aria-pressed',
      'true'
    );
    expect(document.documentElement.lang).toBe('vi');
    expect(localStorage.getItem(LANGUAGE_STORAGE_KEY)).toBe('vi');
  });

  it('starts in English on a first visit, whatever the browser language', () => {
    vi.stubGlobal('navigator', { ...navigator, language: 'vi-VN', languages: ['vi-VN', 'vi'] });

    expect(DEFAULT_LANGUAGE).toBe('en');
    expect(readStoredLanguage()).toBe('en');
  });

  it('restores a saved language and ignores an unsupported one', () => {
    localStorage.setItem(LANGUAGE_STORAGE_KEY, 'vi');
    expect(readStoredLanguage()).toBe('vi');

    localStorage.setItem(LANGUAGE_STORAGE_KEY, 'fr');
    expect(readStoredLanguage()).toBe('en');
  });

  it('falls back to English for a key missing in Vietnamese', () => {
    i18n.addResource('en', 'common', 'testOnly.fallback', 'English text');

    expect(i18n.getFixedT('vi')('testOnly.fallback' as never)).toBe('English text');
  });
});
