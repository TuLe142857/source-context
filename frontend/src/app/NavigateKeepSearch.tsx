import { Navigate, useLocation } from 'react-router-dom';

/** Redirect that keeps the query string and hash (e.g. `?github_connected=true` from GitHub). */
export function NavigateKeepSearch({ to }: { to: string }) {
  const { search, hash } = useLocation();
  return <Navigate to={{ pathname: to, search, hash }} replace />;
}
