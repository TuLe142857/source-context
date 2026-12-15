import { useTranslation } from 'react-i18next';

/** The "sc" mark and product name. */
export function Logo() {
  const { t } = useTranslation();
  return (
    <span className="flex items-center gap-2.5 font-bold whitespace-nowrap">
      <span
        aria-hidden
        className="inline-flex size-5.5 items-center justify-center rounded-chip bg-fg text-tag font-bold text-bg"
      >
        sc
      </span>
      {t('app.name')}
    </span>
  );
}
