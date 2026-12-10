import { useState, type ReactNode } from 'react';
import { Check, Copy } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { IconButton } from '@/components/ui/icon-button';
import { copyText } from '@/lib/copyText';
import { notify } from '@/lib/notify';
import { cn } from '@/lib/utils';

/**
 * DESIGN.md §6 Code block: `--bg`, border, radius 8, copy button. `copy` is the exact text put on
 * the clipboard (children may add comments that should not be copied).
 */
export function CodeBlock({
  copy,
  children,
  label,
  className,
}: {
  copy: string;
  children?: ReactNode;
  /** Small caption above the block. */
  label?: ReactNode;
  className?: string;
}) {
  const { t } = useTranslation();
  const [copied, setCopied] = useState(false);
  const onCopy = async () => {
    if (await copyText(copy)) {
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } else {
      notify.error(t('actions.copy'));
    }
  };
  return (
    <div className={cn('flex min-w-0 flex-col gap-1.5', className)}>
      {label && <span className="text-small text-muted">{label}</span>}
      <div className="relative">
        <pre className="overflow-x-auto rounded-table border bg-bg py-3 pr-12 pl-3.5 text-small">
          <code>{children ?? copy}</code>
        </pre>
        <IconButton
          size="sm"
          aria-label={copied ? t('actions.copied') : t('actions.copy')}
          onClick={() => void onCopy()}
          className="absolute top-2 right-2"
        >
          {copied ? <Check className="text-ok" /> : <Copy />}
        </IconButton>
      </div>
    </div>
  );
}
