/** "An Nguyễn" → "AN", "an.nguyen" → "AN". */
export function initials(name: string | null | undefined, fallback: string): string {
  const source = name?.trim() || fallback;
  const words = source.split(/\s+/).filter(Boolean);
  const letters =
    words.length > 1 ? `${words[0][0]}${words[words.length - 1][0]}` : source.slice(0, 2);
  return letters.toUpperCase();
}
