/* Search helpers (STEP 39), pure so Vitest covers them.

   The lists are searched on the server (utf8mb4_unicode_ci: "ë" = "e", "ç" = "c", capitals do not matter);
   these give the same matching for what the browser already holds (the map's villages and streets). */

/** Lower case without accents: "Çarshia e Gjatë" → "carshia e gjate". */
export function fold(text) {
  return String(text ?? '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/\s+/g, ' ')
    .trim()
}

/** The search words (as the server: at most 6, each at most 60 characters). */
export function searchWords(query) {
  return fold(query).split(' ').filter(Boolean).slice(0, 6).map((word) => word.slice(0, 60))
}

/** Every word of the query is in one of the texts (an empty query matches everything). */
export function matchesAll(query, texts) {
  const words = searchWords(query)
  if (words.length === 0) return true
  const haystack = texts.map(fold)
  return words.every((word) => haystack.some((text) => text.includes(word)))
}

/** How well a name matches: 0 = the name starts with the query, 1 = a word starts with it, 2 = elsewhere,
    null = no match. Used to rank the places on the map. */
export function matchRank(query, name) {
  const q = fold(query)
  const text = fold(name)
  if (!q || !text.includes(q)) return null
  if (text.startsWith(q)) return 0
  return text.split(/[\s\-–.,]+/).some((word) => word.startsWith(q)) ? 1 : 2
}

/** The URL search params with `q` set (or removed when blank), keeping every other param. */
export function withQuery(params, query) {
  const next = new URLSearchParams(params)
  const clean = String(query ?? '').trim()
  if (clean) next.set('q', clean)
  else next.delete('q')
  return next
}
