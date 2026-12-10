import type { ReactNode } from 'react';

/** "No account yet? Create one" row under the form, above a hairline. */
export function AuthFooter({ children }: { children: ReactNode }) {
  return <p className="border-t pt-5 text-muted [&_a]:font-semibold [&_a]:text-fg">{children}</p>;
}
