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

/** The search box's pause before it searches (STEP 39), now with the NEWEST handler (STEP 42). The box gives
    the handler of each render (`update`); when the typing pauses the text goes to the one current then, never
    to the one of the render the key was typed in. Before, a tab clicked within the pause (Caktimi, the lists)
    was undone: the old handler wrote the search into the URL as it was before the click, with the old tab. */
export function searchSender(delay, onSearch) {
  let handler = onSearch
  let timer = null
  return {
    update(next) {
      handler = next
    },
    /** typed: search once the typing pauses */
    change(text) {
      clearTimeout(timer)
      timer = setTimeout(() => {
        timer = null
        handler(text)
      }, delay)
    },
    /** now (Enter, ×, Escape) */
    send(text) {
      clearTimeout(timer)
      timer = null
      handler(text)
    },
    cancel() {
      clearTimeout(timer)
      timer = null
    },
  }
}
