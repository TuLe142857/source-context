/** Display form of a project path: the repository root ('') is shown as '/'. */
export function formatProjectPath(path: string): string {
  return path === '' ? '/' : path;
}

export function formatDateTime(value?: string | null): string {
  if (!value) return '—';
  return new Date(value).toLocaleString();
}
