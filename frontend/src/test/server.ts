import { setupServer } from 'msw/node';

const baseUrl = import.meta.env.VITE_API_BASE_URL;
if (!baseUrl) {
  throw new Error('VITE_API_BASE_URL must be set for tests (see vitest.config.ts)');
}

/** Base URL the app's axios clients use under Vitest. Build MSW handler URLs from it. */
export const API_URL: string = baseUrl;

/** Shared MSW server. Tests register handlers with `server.use(...)`; they are reset after each test. */
export const server = setupServer();
