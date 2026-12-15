import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http as mswHttp, HttpResponse } from 'msw';
import { beforeEach, describe, expect, it } from 'vitest';
import i18n from '@/i18n';
import { installMatchMedia } from '@/test/matchMedia';
import { mockSignedInBackend, renderApp, testUser } from '@/test/renderApp';
import { API_URL, server } from '@/test/server';

const ok = (data: unknown) => HttpResponse.json({ success: true, data, message: null });
const fail = (status: number, code: string) =>
  HttpResponse.json({ success: false, error_code: code, message: 'backend text' }, { status });

describe('auth pages', () => {
  beforeEach(async () => {
    installMatchMedia(false, 1280);
    await i18n.changeLanguage('en');
  });

  describe('sign in', () => {
    it('validates the fields before calling the API', async () => {
      renderApp('/login');
      await userEvent.click(await screen.findByRole('button', { name: 'Sign in' }));

      expect(await screen.findAllByText('This field is required.')).toHaveLength(2);
      expect(screen.getByLabelText('Username or email')).toHaveAttribute('aria-invalid', 'true');
    });

    it('shows a wrong password under the password field', async () => {
      server.use(mswHttp.post(`${API_URL}/auth/login`, () => fail(401, 'INVALID_CREDENTIALS')));
      renderApp('/login');

      await userEvent.type(await screen.findByLabelText('Username or email'), 'an');
      await userEvent.type(screen.getByLabelText('Password'), 'wrong');
      await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));

      expect(await screen.findByText('Incorrect username or password.')).toBeInTheDocument();
      expect(screen.getByLabelText('Password')).toHaveAttribute('aria-invalid', 'true');
      expect(screen.queryByText('backend text')).not.toBeInTheDocument();
    });

    it('returns to the page the visitor came from', async () => {
      mockSignedInBackend();
      server.use(mswHttp.post(`${API_URL}/auth/login`, () => ok({ user: testUser })));
      const { router } = renderApp('/login');
      await router.navigate('/login', { state: { from: { pathname: '/settings/tokens' } } });

      await userEvent.type(await screen.findByLabelText('Username or email'), 'an');
      await userEvent.type(screen.getByLabelText('Password'), 'secret');
      await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));

      await waitFor(() => expect(router.state.location.pathname).toBe('/settings/tokens'));
    });
  });

  describe('register', () => {
    it('sends a code, then creates the account', async () => {
      mockSignedInBackend();
      let verifyBody: unknown = null;
      server.use(
        mswHttp.post(`${API_URL}/auth/register`, () => ok(null)),
        mswHttp.post(`${API_URL}/auth/register/verify-otp`, async ({ request }) => {
          verifyBody = await request.json();
          return ok({ user: testUser });
        })
      );
      const { router } = renderApp('/register');

      expect(await screen.findByText('Step 1/2')).toBeInTheDocument();
      await userEvent.type(screen.getByLabelText('Email'), 'an@example.com');
      await userEvent.click(screen.getByRole('button', { name: 'Send code' }));

      expect(await screen.findByText('Step 2/2')).toBeInTheDocument();
      expect(screen.getByText('an@example.com')).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /Resend in 1:00|Resend in 0:59/ })).toBeDisabled();

      await userEvent.type(screen.getByLabelText('Verification code'), '12');
      await userEvent.type(screen.getByLabelText('Username'), 'an');
      await userEvent.type(screen.getByLabelText('Password'), 'short');
      await userEvent.click(screen.getByRole('button', { name: 'Create account' }));
      expect(await screen.findByText('Enter the 6-digit code.')).toBeInTheDocument();
      expect(screen.getByText('At least 8 characters.')).toHaveClass('text-err');

      await userEvent.clear(screen.getByLabelText('Verification code'));
      await userEvent.type(screen.getByLabelText('Verification code'), '123456');
      await userEvent.type(screen.getByLabelText('Password'), '-and-longer');
      await userEvent.click(screen.getByRole('button', { name: 'Create account' }));

      await waitFor(() => expect(router.state.location.pathname).toBe('/workspaces'));
      expect(verifyBody).toEqual({
        email: 'an@example.com',
        otp: '123456',
        username: 'an',
        password: 'short-and-longer',
        full_name: null,
      });
    });

    it('shows a wrong code under the code field', async () => {
      server.use(
        mswHttp.post(`${API_URL}/auth/register`, () => ok(null)),
        mswHttp.post(`${API_URL}/auth/register/verify-otp`, () => fail(400, 'INVALID_CODE'))
      );
      renderApp('/register');
      await userEvent.type(await screen.findByLabelText('Email'), 'an@example.com');
      await userEvent.click(screen.getByRole('button', { name: 'Send code' }));

      await userEvent.type(await screen.findByLabelText('Verification code'), '000000');
      await userEvent.type(screen.getByLabelText('Username'), 'an');
      await userEvent.type(screen.getByLabelText('Password'), 'long-enough');
      await userEvent.click(screen.getByRole('button', { name: 'Create account' }));

      expect(await screen.findByText('The code is not correct.')).toBeInTheDocument();
      expect(screen.getByLabelText('Verification code')).toHaveAttribute('aria-invalid', 'true');
    });
  });

  describe('forgot password', () => {
    it('goes from the account to a new password to done', async () => {
      let resetBody: unknown = null;
      server.use(
        mswHttp.post(`${API_URL}/auth/password/forgot`, () =>
          ok({ masked_email: 'an***@example.com' })
        ),
        mswHttp.post(`${API_URL}/auth/password/reset`, async ({ request }) => {
          resetBody = await request.json();
          return ok(null);
        })
      );
      renderApp('/forgot-password');

      await userEvent.type(await screen.findByLabelText('Username or email'), 'an');
      await userEvent.click(screen.getByRole('button', { name: 'Send code' }));

      expect(await screen.findByText('an***@example.com')).toBeInTheDocument();
      await userEvent.type(screen.getByLabelText('Verification code'), '123456');
      await userEvent.type(screen.getByLabelText('New password'), 'new-password');
      await userEvent.type(screen.getByLabelText('Confirm new password'), 'different');
      await userEvent.click(screen.getByRole('button', { name: 'Reset password' }));
      expect(await screen.findByText('The passwords do not match.')).toBeInTheDocument();

      await userEvent.clear(screen.getByLabelText('Confirm new password'));
      await userEvent.type(screen.getByLabelText('Confirm new password'), 'new-password');
      await userEvent.click(screen.getByRole('button', { name: 'Reset password' }));

      expect(await screen.findByRole('heading', { name: 'Password reset' })).toBeInTheDocument();
      expect(screen.getByRole('link', { name: 'Sign in' })).toHaveAttribute('href', '/login');
      expect(resetBody).toEqual({
        username_or_email: 'an',
        otp: '123456',
        new_password: 'new-password',
      });
    });
  });
});
