/** Shared by Dialog and AlertDialog (DESIGN.md §6 Dialog). */
export const overlayClass =
  'fixed inset-0 z-50 bg-backdrop duration-100 data-open:animate-in data-open:fade-in-0 data-closed:animate-out data-closed:fade-out-0';

export const contentClass =
  'fixed top-1/2 left-1/2 z-50 flex max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] max-w-dialog -translate-x-1/2 -translate-y-1/2 flex-col gap-4 overflow-y-auto rounded-dialog border bg-surface p-6 text-fg shadow-dialog duration-100 outline-none data-open:animate-in data-open:fade-in-0 data-open:zoom-in-95 data-closed:animate-out data-closed:fade-out-0 data-closed:zoom-out-95';

export const headerClass = 'flex flex-col gap-1';
export const footerClass = 'flex flex-wrap justify-end gap-2 pt-1';
export const titleClass = 'text-h2';
export const descriptionClass = 'text-muted';
