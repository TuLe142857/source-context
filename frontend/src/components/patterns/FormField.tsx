import { useId, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import i18n from '@/i18n';
import { cn } from '@/lib/utils';

/** Props a field control needs to be wired to its label, hint and error. */
export interface FieldControlProps {
  id: string;
  'aria-invalid': boolean;
  'aria-describedby': string | undefined;
}

/**
 * Label above, hint below (12px muted), error below (12px `--err`) and `aria-invalid` on the
 * control (DESIGN.md §6 Input). `error` is a `validation:` key from a zod schema, or an already
 * translated message (API errors).
 */
export function FormField({
  label,
  labelAside,
  hint,
  error,
  children,
  className,
}: {
  label: ReactNode;
  /** Right side of the label row, e.g. "Forgot password?". */
  labelAside?: ReactNode;
  hint?: ReactNode;
  error?: string;
  children: (control: FieldControlProps) => ReactNode;
  className?: string;
}) {
  const { t } = useTranslation('validation');
  const id = useId();
  const hintId = hint ? `${id}-hint` : undefined;
  const errorId = error ? `${id}-error` : undefined;
  const message =
    error && i18n.exists(error, { ns: 'validation' }) ? t(error as 'required') : error;

  return (
    <div className={cn('flex flex-col gap-1.5', className)}>
      <div className="flex items-baseline justify-between gap-3">
        <label htmlFor={id} className="font-medium">
          {label}
        </label>
        {labelAside}
      </div>
      {children({
        id,
        'aria-invalid': Boolean(error),
        'aria-describedby': [errorId, hintId].filter(Boolean).join(' ') || undefined,
      })}
      {error && (
        <p id={errorId} className="text-small text-err">
          {message}
        </p>
      )}
      {hint && !error && (
        <p id={hintId} className="text-small text-muted">
          {hint}
        </p>
      )}
    </div>
  );
}
