import { readFileSync } from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';

// Read from disk: Vitest does not process CSS imports (they come back empty).
const css = readFileSync(path.join(import.meta.dirname, 'tokens.css'), 'utf8');

/** DESIGN.md §8: text tokens keep ≥ 4.5:1 against every background token, in both themes. */

function tokens(selector: string): Record<string, string> {
  const start = css.indexOf(`${selector} {`);
  const body = css.slice(start, css.indexOf('}', start));
  return Object.fromEntries(
    [...body.matchAll(/--([\w-]+):\s*(#[0-9a-f]{6})/gi)].map((m) => [m[1], m[2]])
  );
}

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5]
    .map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

const themes = { light: tokens('.light'), dark: tokens('.dark') };
const TEXT = ['fg', 'muted', 'accent', 'ok', 'warn', 'err'];
const BACKGROUNDS = ['bg', 'surface', 'surface-header', 'subtle'];

describe('token contrast', () => {
  for (const [theme, values] of Object.entries(themes)) {
    it(`${theme}: every text token is ≥ 4.5:1 on every background`, () => {
      for (const text of TEXT) {
        for (const background of BACKGROUNDS) {
          const ratio = contrast(values[text], values[background]);
          expect(ratio, `${theme} --${text} on --${background}`).toBeGreaterThanOrEqual(4.5);
        }
      }
    });

    it(`${theme}: filled buttons are readable`, () => {
      expect(contrast(values.bg, values.fg)).toBeGreaterThanOrEqual(4.5); // primary
      expect(contrast(values.surface, values.err)).toBeGreaterThanOrEqual(4.5); // danger
    });
  }
});
