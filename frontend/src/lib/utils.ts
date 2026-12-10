import { type ClassValue, clsx } from 'clsx';
import { extendTailwindMerge } from 'tailwind-merge';

/**
 * tailwind-merge must know the custom theme scales of src/styles/theme.css; otherwise it reads
 * `text-body` as a text colour and `cn('text-body', 'text-muted')` would drop one of the two.
 */
const twMerge = extendTailwindMerge({
  extend: {
    theme: {
      text: ['display', 'h1', 'h2', 'body', 'small', 'tag'],
      radius: ['chip', 'control', 'table', 'card', 'dialog'],
      shadow: ['menu', 'dialog', 'toast'],
      spacing: ['header', 'sidebar', 'rail'],
      container: ['content', 'dialog'],
    },
  },
});

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}
