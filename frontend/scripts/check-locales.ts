/**
 * Fails when a namespace does not have exactly the same keys in every language
 * (src/i18n/locales/<lang>/<namespace>.json). Plural forms (_one/_other) are compared as written.
 * Run: node scripts/check-locales.ts (part of `npm run lint`).
 */
import { readdirSync, readFileSync } from 'node:fs';
import path from 'node:path';

const root = path.join(import.meta.dirname, '..', 'src', 'i18n', 'locales');
const languages = readdirSync(root);

function keysOf(value: unknown, prefix = ''): string[] {
  if (typeof value !== 'object' || value === null) return [prefix];
  return Object.entries(value).flatMap(([key, child]) =>
    keysOf(child, prefix ? `${prefix}.${key}` : key)
  );
}

const namespaces = new Set(
  languages.flatMap((language) =>
    readdirSync(path.join(root, language)).filter((file) => file.endsWith('.json'))
  )
);

let problems = 0;
for (const file of namespaces) {
  const keysByLanguage = new Map<string, Set<string>>();
  for (const language of languages) {
    try {
      const json: unknown = JSON.parse(readFileSync(path.join(root, language, file), 'utf8'));
      keysByLanguage.set(language, new Set(keysOf(json)));
    } catch {
      console.error(`✗ ${language}/${file}: missing or not valid JSON`);
      problems += 1;
    }
  }
  const all = new Set([...keysByLanguage.values()].flatMap((keys) => [...keys]));
  for (const [language, keys] of keysByLanguage) {
    for (const key of all) {
      if (!keys.has(key)) {
        console.error(`✗ ${language}/${file}: missing "${key}"`);
        problems += 1;
      }
    }
  }
}

if (problems > 0) {
  console.error(`\ncheck-locales: ${problems} problem(s).`);
  process.exit(1);
}
console.log(`check-locales: ${namespaces.size} namespaces × ${languages.length} languages match.`);
