import { useEffect, useState, type ReactNode } from 'react';

/** Renders its children only after `ms` (DESIGN.md §6: skeletons appear after 300ms, never sooner). */
export function Delayed({ ms = 300, children }: { ms?: number; children: ReactNode }) {
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    const timer = window.setTimeout(() => setVisible(true), ms);
    return () => window.clearTimeout(timer);
  }, [ms]);
  return visible ? children : null;
}
