import { useTranslation } from 'react-i18next';
import { SegmentedControl, type SegmentedOption } from '@/components/patterns/SegmentedControl';
import type { Language } from './config';
import { useLanguage } from './useLanguage';

/** VI / EN picker, shown in the avatar menu and on the auth pages. */
export function LanguageToggle({ className }: { className?: string }) {
  const { t } = useTranslation();
  const { language, setLanguage } = useLanguage();

  const options: SegmentedOption<Language>[] = [
    { value: 'vi', label: t('language.vi'), short: 'VI' },
    { value: 'en', label: t('language.en'), short: 'EN' },
  ];

  return (
    <SegmentedControl
      label={t('language.label')}
      options={options}
      value={language}
      onChange={setLanguage}
      className={className}
    />
  );
}
