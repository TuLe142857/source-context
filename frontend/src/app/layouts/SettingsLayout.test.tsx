import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import i18n from '@/i18n';
import { installMatchMedia } from '@/test/matchMedia';
import { mockSignedInBackend, renderApp } from '@/test/renderApp';
import { SIDEBAR_STORAGE_KEY } from './SettingsLayout';

function sidebar() {
  return within(screen.getByRole('navigation', { name: 'Settings' }));
}

describe('settings sidebar', () => {
  beforeEach(async () => {
    await i18n.changeLanguage('en');
    mockSignedInBackend();
  });

  it('is open on desktop and collapses to a rail, remembered across visits', async () => {
    installMatchMedia(false, 1280);
    const first = renderApp('/settings/github');

    await screen.findByRole('navigation', { name: 'Settings' });
    expect(sidebar().getByRole('link', { name: 'GitHub App' })).toHaveAttribute(
      'aria-current',
      'page'
    );
    expect(sidebar().getByText('Tokens')).toBeVisible();

    await userEvent.click(sidebar().getByRole('button', { name: 'Collapse sidebar' }));
    expect(sidebar().queryByText('Tokens')).not.toBeInTheDocument();
    expect(sidebar().getByRole('link', { name: 'Tokens' })).toHaveAttribute('title', 'Tokens');
    expect(localStorage.getItem(SIDEBAR_STORAGE_KEY)).toBe('collapsed');
    first.unmount();

    renderApp('/settings/github');
    await screen.findByRole('navigation', { name: 'Settings' });
    expect(sidebar().getByRole('button', { name: 'Expand sidebar' })).toHaveAttribute(
      'aria-expanded',
      'false'
    );
  });

  it('is a rail below 1024px that opens as an overlay and closes on Esc', async () => {
    installMatchMedia(false, 800);
    renderApp('/settings/github');

    const toggle = await screen.findByRole('button', { name: 'Expand sidebar' });
    expect(sidebar().queryByText('Account')).not.toBeInTheDocument();

    await userEvent.click(toggle);
    expect(sidebar().getByText('Account')).toBeVisible();

    await userEvent.keyboard('{Escape}');
    expect(sidebar().queryByText('Account')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Expand sidebar' })).toHaveFocus();
    expect(localStorage.getItem(SIDEBAR_STORAGE_KEY)).toBeNull();
  });

  it('closes the overlay when a page is picked', async () => {
    installMatchMedia(false, 800);
    const { router } = renderApp('/settings/github');

    await userEvent.click(await screen.findByRole('button', { name: 'Expand sidebar' }));
    const overlayLinks = sidebar().getAllByRole('link', { name: 'Account' });
    await userEvent.click(overlayLinks[overlayLinks.length - 1]);

    expect(router.state.location.pathname).toBe('/settings/account');
    expect(sidebar().queryByText('Account')).not.toBeInTheDocument();
  });
});
