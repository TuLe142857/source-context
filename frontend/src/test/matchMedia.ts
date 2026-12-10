/**
 * jsdom has no `matchMedia`. This stub answers `(prefers-color-scheme: dark)` and
 * `(min-width|max-width: Npx)` against a fake viewport, and fires `change` like a browser when a
 * test flips the OS theme with `setSystemDark()`.
 */
type Listener = (event: MediaQueryListEvent) => void;

let systemDark = false;
let viewportWidth = 1280;
const listeners = new Set<Listener>();

function evaluate(query: string): boolean {
  if (query.includes('prefers-color-scheme: dark')) return systemDark;
  const min = /min-width:\s*(\d+)px/.exec(query);
  if (min) return viewportWidth >= Number(min[1]);
  const max = /max-width:\s*(\d+)px/.exec(query);
  if (max) return viewportWidth <= Number(max[1]);
  return false;
}

export function installMatchMedia(initialDark = false, width = 1280): void {
  systemDark = initialDark;
  viewportWidth = width;
  listeners.clear();
  window.matchMedia = (query: string): MediaQueryList =>
    ({
      get matches() {
        return evaluate(query);
      },
      media: query,
      onchange: null,
      addEventListener: (_type: string, listener: Listener) => listeners.add(listener),
      removeEventListener: (_type: string, listener: Listener) => listeners.delete(listener),
      addListener: (listener: Listener) => listeners.add(listener),
      removeListener: (listener: Listener) => listeners.delete(listener),
      dispatchEvent: () => true,
    }) as unknown as MediaQueryList;
}

export function setSystemDark(dark: boolean): void {
  systemDark = dark;
  for (const listener of listeners) {
    listener({ matches: dark } as MediaQueryListEvent);
  }
}
