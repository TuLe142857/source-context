import { defineConfig, mergeConfig } from 'vitest/config';
import viteConfig from './vite.config.ts';

// jsdom's XMLHttpRequest enforces CORS, so the test API shares the page's origin:
// MSW handlers then need no CORS headers. Handlers build URLs from API_URL (src/test/server.ts).
const TEST_ORIGIN = 'http://localhost:3000';

export default mergeConfig(
  viteConfig,
  defineConfig({
    test: {
      environment: 'jsdom',
      environmentOptions: { jsdom: { url: TEST_ORIGIN } },
      setupFiles: ['./src/test/setup.ts'],
      include: ['src/**/*.test.{ts,tsx}'],
      env: { VITE_API_BASE_URL: `${TEST_ORIGIN}/api/v1` },
      restoreMocks: true,
    },
  })
);
