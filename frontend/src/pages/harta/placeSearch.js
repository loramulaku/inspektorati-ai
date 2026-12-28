import { fold, matchRank } from '../../utils/search'

/* The places the map's search box offers (STEP 39): villages and streets, from the places the page already
   has (GET /harta/vendet, stored in the app: no geocoding service is ever asked). Any of a place's names
   counts (Albanian, Serbian, the other spellings); "ë" = "e", "ç" = "c", capitals do not matter. */

export const VILLAGE_ZOOM = 13.5
export const STREET_ZOOM = 16.5

function bestRank(query, names) {
  let best = null
  for (const name of names) {
    const rank = matchRank(query, name)
    if (rank !== null && (best === null || rank < best)) best = rank
  }
  return best
}

/** [{ kind: 'fshat' | 'rruge', name, village, lng, lat, zoom }]: the best matches first (the start of the
    name, then of a word, then elsewhere; villages before streets; then by name), at most `limit`. A query
    shorter than 2 letters finds nothing (every street has an "a"). */
export function findPlaces(places, query, limit = 6) {
  if (!places || fold(query).length < 2) return []
  const found = []
  for (const feature of places.fshatrat?.features ?? []) {
    const p = feature.properties
    const rank = bestRank(query, [p.emri, p.emri_sr, ...(p.emrat ?? [])].filter(Boolean))
    if (rank !== null && p.qendra) {
      found.push({ kind: 'fshat', name: p.emri, village: null, lng: p.qendra[0], lat: p.qendra[1], zoom: VILLAGE_ZOOM, rank, order: 0 })
    }
  }
  const seen = new Set()
  for (const feature of places.rruget?.features ?? []) {
    const p = feature.properties
    const rank = bestRank(query, [p.emri, ...(p.emrat ?? [])].filter(Boolean))
    const key = `${fold(p.emri)}|${p.fshati ?? ''}`
    // a street is often several pieces in the data: one entry per street and village
    if (rank !== null && p.mesi && !seen.has(key)) {
      seen.add(key)
      found.push({ kind: 'rruge', name: p.emri, village: p.fshati ?? null, lng: p.mesi[0], lat: p.mesi[1], zoom: STREET_ZOOM, rank, order: 1 })
    }
  }
  found.sort((a, b) => a.rank - b.rank || a.order - b.order || a.name.localeCompare(b.name, 'sq'))
  return found.slice(0, limit).map(({ rank: _rank, order: _order, ...place }) => place)
}
