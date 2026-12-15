import { describe, expect, it } from 'vitest';
import { cn } from '@/lib/utils';

describe('cn', () => {
  it('keeps a custom text size next to a text colour', () => {
    expect(cn('text-body', 'text-muted')).toBe('text-body text-muted');
  });

  it('lets a later custom size, radius or shadow win', () => {
    expect(cn('text-body text-small')).toBe('text-small');
    expect(cn('rounded-control', 'rounded-card')).toBe('rounded-card');
    expect(cn('shadow-menu', 'shadow-dialog')).toBe('shadow-dialog');
  });
});
