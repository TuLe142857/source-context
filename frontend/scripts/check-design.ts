/**
 * Enforces DESIGN.md in components: colours come from the semantic tokens only.
 * Flags in src/**\/*.tsx (tests excluded): hex or rgb()/hsl() colours, Tailwind palette colours
 * (bg-red-500, text-white …) and arbitrary colour or font-size values (bg-[#…], text-[13px]).
 * Run: node scripts/check-design.ts (part of `npm run lint`).
 */
import { readdirSync, readFileSync } from 'node:fs';
import path from 'node:path';

const src = path.join(import.meta.dirname, '..', 'src');

const PALETTE =
  'slate|gray|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose';
const PREFIX =
  'bg|text|border|border-[trblxy]|ring|ring-offset|outline|fill|stroke|from|via|to|divide|shadow|accent|caret|decoration|placeholder';

const rules: { name: string; pattern: RegExp }[] = [
  { name: 'hex colour', pattern: /(['"`])#[0-9a-fA-F]{3,8}\1|:\s*#[0-9a-fA-F]{3,8}\b/ },
  { name: 'rgb()/hsl() colour', pattern: /\b(?:rgba?|hsla?)\(/ },
  {
    name: 'Tailwind palette colour',
    pattern: new RegExp(`\\b(?:${PREFIX})-(?:${PALETTE})-\\d{2,3}\\b`),
  },
  { name: 'white/black utility', pattern: new RegExp(`\\b(?:${PREFIX})-(?:white|black)\\b`) },
  { name: 'arbitrary colour', pattern: new RegExp(`\\b(?:${PREFIX})-\\[(?:#|rgb|hsl|color)`) },
  { name: 'arbitrary font size', pattern: /\btext-\[\d/ },
];

function files(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) return files(full);
    return entry.name.endsWith('.tsx') && !entry.name.endsWith('.test.tsx') ? [full] : [];
  });
}

let problems = 0;
for (const file of files(src)) {
  readFileSync(file, 'utf8')
    .split('\n')
    .forEach((line, index) => {
      for (const rule of rules) {
        if (rule.pattern.test(line)) {
          console.error(`✗ ${path.relative(src, file)}:${index + 1} ${rule.name}: ${line.trim()}`);
          problems += 1;
        }
      }
    });
}

if (problems > 0) {
  console.error(
    `\ncheck-design: ${problems} problem(s). Use the tokens in src/styles (DESIGN.md §2).`
  );
  process.exit(1);
}
console.log('check-design: no raw colours or font sizes in components.');
