import type { ReactNode } from 'react';
import type { Params } from 'react-router-dom';

type NavKey = 'nav.workspaces' | 'nav.settings' | 'nav.account' | 'nav.tokens' | 'nav.github';

export interface Crumb {
  /** A `common:nav.*` key, or a ready label (e.g. a workspace name component). */
  labelKey?: NavKey;
  label?: ReactNode;
  /** Link target; the last crumb is the current page and is not a link. */
  to?: string;
}

/** `handle` of a route that adds an item to the header breadcrumb. */
export interface RouteHandle {
  crumb?: (params: Params) => Crumb;
}
