import { describe, expect, it } from 'vitest';
import { SUPPORTED_LANGUAGES } from './config';

/** Every key must exist in every language (and nothing extra), namespace by namespace. */
const files = import.meta.glob<Record<string, unknown>>('./locales/*/*.json', {
  eager: true,
  import: 'default',
});

function keysOf(value: unknown, prefix = ''): string[] {
  if (typeof value !== 'object' || value === null) {
    return [prefix];
  }
  return Object.entries(value).flatMap(([key, child]) =>
    keysOf(child, prefix ? `${prefix}.${key}` : key)
  );
}

const byNamespace = new Map<string, Map<string, string[]>>();
for (const [path, content] of Object.entries(files)) {
  const [, language, namespace] = /\.\/locales\/([^/]+)\/([^/]+)\.json$/.exec(path) ?? [];
  if (!language || !namespace) continue;
  const languages = byNamespace.get(namespace) ?? new Map<string, string[]>();
  languages.set(language, keysOf(content).sort());
  byNamespace.set(namespace, languages);
}

describe('locales', () => {
  it('has at least the common namespace', () => {
    expect(byNamespace.has('common')).toBe(true);
  });

  for (const [namespace, languages] of byNamespace) {
    it(`"${namespace}" has the same keys in ${SUPPORTED_LANGUAGES.join(' and ')}`, () => {
      const reference = languages.get('en');
      for (const language of SUPPORTED_LANGUAGES) {
        expect(languages.get(language), `${language}/${namespace}.json`).toEqual(reference);
      }
    });
  }
});
