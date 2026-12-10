import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { RouterProvider } from 'react-router-dom';
import '@/styles/index.css';
import { AppProviders } from '@/app/providers';
import { router } from '@/app/router';
import { setupApiLanguage } from '@/lib/apiLanguage';
import { setupSessionHandling } from '@/lib/session';

setupSessionHandling();
setupApiLanguage();

const root = document.getElementById('root');
if (!root) {
  throw new Error('Missing #root element in index.html');
}

createRoot(root).render(
  <StrictMode>
    <AppProviders>
      <RouterProvider router={router} />
    </AppProviders>
  </StrictMode>
);
