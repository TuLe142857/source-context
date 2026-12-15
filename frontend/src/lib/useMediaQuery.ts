import { useSyncExternalStore } from 'react';

/** Whether a CSS media query matches, updated when it changes. */
export function useMediaQuery(query: string): boolean {
  return useSyncExternalStore(
    (onChange) => {
      if (typeof window.matchMedia !== 'function') return () => {};
      const list = window.matchMedia(query);
      list.addEventListener('change', onChange);
      return () => list.removeEventListener('change', onChange);
    },
    () => (typeof window.matchMedia === 'function' ? window.matchMedia(query).matches : false),
    () => false
  );
}

/** DESIGN.md §5: at 1024px and up the settings sidebar can stay open beside the content. */
export const DESKTOP_QUERY = '(min-width: 1024px)';
