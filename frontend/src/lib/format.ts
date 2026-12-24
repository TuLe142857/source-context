import i18n from '@/i18n';

/**
 * Dates and numbers in the active language. Components that call these must re-render on a
 * language change (they do when they use `useTranslation`).
 */
function locale(): string {
  return i18n.resolvedLanguage ?? 'en';
}

function toDate(value: string | number | Date): Date {
  return value instanceof Date ? value : new Date(value);
}

/** "Sep 2, 2026" / "02/09/2026". */
export function formatDate(value: string | number | Date | null | undefined): string {
  if (value === null || value === undefined) return '—';
  const options: Intl.DateTimeFormatOptions =
    locale() === 'vi'
      ? { day: '2-digit', month: '2-digit', year: 'numeric' }
      : { month: 'short', day: 'numeric', year: 'numeric' };
  return new Intl.DateTimeFormat(locale(), options).format(toDate(value));
}

/** Date and time, e.g. "Sep 2, 2026, 14:05". */
export function formatDateTime(value: string | number | Date | null | undefined): string {
  if (value === null || value === undefined) return '—';
  return new Intl.DateTimeFormat(locale(), { dateStyle: 'medium', timeStyle: 'short' }).format(
    toDate(value)
  );
}

/** "2 min ago" / "2 phút trước"; falls back to the date after a week. */
export function formatRelativeTime(value: string | number | Date, now = Date.now()): string {
  const seconds = Math.round((toDate(value).getTime() - now) / 1000);
  const abs = Math.abs(seconds);
  const format = new Intl.RelativeTimeFormat(locale(), { numeric: 'auto', style: 'short' });
  if (abs < 60) return format.format(seconds, 'second');
  if (abs < 3600) return format.format(Math.round(seconds / 60), 'minute');
  if (abs < 86400) return format.format(Math.round(seconds / 3600), 'hour');
  if (abs < 7 * 86400) return format.format(Math.round(seconds / 86400), 'day');
  return formatDate(value);
}

export function formatNumber(value: number): string {
  return new Intl.NumberFormat(locale()).format(value);
}

/** Display form of a project path: the repository root ('') is shown as '/'. */
export function formatProjectPath(path: string): string {
  return path === '' ? '/' : path;
}
