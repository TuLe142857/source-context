import path from 'node:path';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      '@': path.resolve(import.meta.dirname, './src'),
    },
  },
  // No dev-server proxy: the app calls the API directly at VITE_API_BASE_URL, as in prod.
  server: {
    host: '0.0.0.0',
    allowedHosts: true,
  },
});
