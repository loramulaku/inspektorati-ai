import { markerId, statusGroup } from './constants'

/* Offline geometry and text helpers of the map (STEP 32). They mirror app/services/harta.py:
   the same data (GET /harta/vendet), the same rules, no outside service. */

/** Ray casting: is the point inside the ring ([lng, lat] pairs)? */
function inRing(lng, lat, ring) {
  let inside = false
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i]
    const [xj, yj] = ring[j]
    if (yi > lat !== yj > lat && lng < ((xj - xi) * (lat - yi)) / (yj - yi) + xi) inside = !inside
  }
  return inside
}

/** The polygons of a GeoJSON Polygon / MultiPolygon geometry. */
export function polygonsOf(geometry) {
  if (!geometry) return []
  if (geometry.type === 'Polygon') return [geometry.coordinates]
  if (geometry.type === 'MultiPolygon') return geometry.coordinates
  return []
}

/** Inside an outer ring and outside its holes, in one of the polygons. */
export function inPolygons(lng, lat, polygons) {
  return polygons.some(
    (polygon) => polygon.length > 0 && inRing(lng, lat, polygon[0]) && !polygon.slice(1).some((hole) => inRing(lng, lat, hole)),
  )
}

export function insideMunicipality(places, lng, lat) {
  if (!places || !Number.isFinite(lng) || !Number.isFinite(lat)) return false
  return inPolygons(lng, lat, polygonsOf(places.kufiri.features[0].geometry))
}

/** A polygon covering the world with the municipality cut out: the veil outside it. */
export function outsideMask(boundary) {
  const world = [[-180, -85], [180, -85], [180, 85], [-180, 85], [-180, -85]]
  const holes = polygonsOf(boundary.features[0].geometry).map((polygon) => polygon[0])
  return { type: 'Feature', properties: {}, geometry: { type: 'Polygon', coordinates: [world, ...holes] } }
}

export function villageAt(places, lng, lat) {
  const village = places.fshatrat.features.find((feature) => inPolygons(lng, lat, polygonsOf(feature.geometry)))
  return village ? village.properties.emri : null
}

function metres(lat, lng, otherLat, otherLng) {
  const x = ((otherLng - lng) * Math.PI) / 180 * Math.cos((((lat + otherLat) / 2) * Math.PI) / 180)
  const y = ((otherLat - lat) * Math.PI) / 180
  return 6371000 * Math.hypot(x, y)
}

function toSegment(lat, lng, a, b) {
  const scale = Math.cos((lat * Math.PI) / 180)
  const [px, py] = [lng * scale, lat]
  const [ax, ay, bx, by] = [a[0] * scale, a[1], b[0] * scale, b[1]]
  const [dx, dy] = [bx - ax, by - ay]
  const t = dx === 0 && dy === 0 ? 0 : Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
  return metres(lat, lng, ay + t * dy, (ax + t * dx) / scale)
}

export const NEAR_STREET_METRES = 250

/** {fshati, rruga}: the village the point is in (else the nearest centre) and the nearest
    named street within 250 m (else null). */
export function nearest(places, lng, lat) {
  let village = villageAt(places, lng, lat)
  if (!village) {
    let best = Infinity
    for (const feature of places.fshatrat.features) {
      const [x, y] = feature.properties.qendra
      const distance = metres(lat, lng, y, x)
      if (distance < best) [best, village] = [distance, feature.properties.emri]
    }
  }
  let street = null
  let bestDistance = NEAR_STREET_METRES
  const marginLat = NEAR_STREET_METRES / 111000
  const marginLng = marginLat / Math.max(Math.cos((lat * Math.PI) / 180), 0.1)
  for (const feature of places.rruget.features) {
    const { type, coordinates } = feature.geometry
    for (const line of type === 'LineString' ? [coordinates] : coordinates) {
      const xs = line.map((p) => p[0])
      const ys = line.map((p) => p[1])
      if (lng < Math.min(...xs) - marginLng || lng > Math.max(...xs) + marginLng) continue
      if (lat < Math.min(...ys) - marginLat || lat > Math.max(...ys) + marginLat) continue
      for (let i = 1; i < line.length; i++) {
        const distance = toSegment(lat, lng, line[i - 1], line[i])
        if (distance < bestDistance) [bestDistance, street] = [distance, feature.properties.emri]
      }
    }
  }
  return { fshati: village, rruga: street }
}

const LETTERS = { ë: 'e', ç: 'c', č: 'c', ć: 'c', š: 's', ž: 'z', đ: 'dj' }

/** Lowercase, ë→e, ç→c, Serbian letters folded, accents and punctuation removed. */
export function normalize(text) {
  return (text ?? '')
    .toLowerCase()
    .replace(/[ëçčćšžđ]/g, (ch) => LETTERS[ch])
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9а-яё]+/g, ' ')
    .trim()
}

/** The picker's search: villages, named points and streets whose name (or another name)
    contains every typed word, villages first. */
export function searchPlaces(places, query, limit = 8) {
  const words = normalize(query).split(' ').filter(Boolean)
  if (!places || words.length === 0) return []
  const fits = (names) => names.some((name) => words.every((word) => normalize(name).includes(word)))
  const result = []
  for (const feature of places.fshatrat.features) {
    const p = feature.properties
    if (fits([p.emri, ...(p.emrat ?? [])])) result.push({ kind: 'fshati', emri: p.emri, fshati: null, qendra: p.qendra })
    for (const point of p.pikat ?? []) {
      if (fits([point.emri, ...(point.emrat ?? [])])) result.push({ kind: 'fshati', emri: point.emri, fshati: p.emri, qendra: point.qendra })
    }
  }
  for (const feature of places.rruget.features) {
    const p = feature.properties
    if (fits([p.emri, ...(p.emrat ?? [])])) result.push({ kind: 'rruga', emri: p.emri, fshati: p.fshati, qendra: p.mesi })
  }
  const starts = (item) => (normalize(item.emri).startsWith(words[0]) ? 0 : 1)
  return result.sort((a, b) => starts(a) - starts(b) || a.emri.localeCompare(b.emri, 'sq')).slice(0, limit)
}

/** The cases whose point is inside the map bounds [[west, south], [east, north]]. */
export function inBounds(cases, bounds) {
  if (!bounds) return cases
  const [[west, south], [east, north]] = bounds
  return cases.filter((c) => c.lng >= west && c.lng <= east && c.lat >= south && c.lat <= north)
}

/** Per village: the number of cases and the most common subcategory. */
export function villageCounts(cases) {
  const result = {}
  for (const c of cases) {
    if (!c.vendbanimi) continue
    const entry = (result[c.vendbanimi] ??= { count: 0, subcategories: {} })
    entry.count += 1
    entry.subcategories[c.nenkategoria] = (entry.subcategories[c.nenkategoria] ?? 0) + 1
  }
  for (const entry of Object.values(result)) {
    entry.top = Object.entries(entry.subcategories).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))[0]?.[0] ?? null
  }
  return result
}

/** The 5 classes of the village layer: 0, then four ranges cut at the quartiles of the
    villages that have cases. Returns [{from, to}] (to = null: "and more"). */
export function villageBreaks(counts) {
  const values = Object.values(counts)
    .map((entry) => entry.count)
    .filter((count) => count > 0)
    .sort((a, b) => a - b)
  const max = values.at(-1) ?? 0
  const cuts = []
  for (const q of [0.25, 0.5, 0.75]) {
    const value = values.length ? values[Math.min(values.length - 1, Math.floor(q * values.length))] : 0
    if (value >= (cuts.at(-1) ?? 0) + 1 && value < max) cuts.push(value)
  }
  const ranges = [{ from: 0, to: 0 }]
  let from = 1
  for (const cut of cuts) {
    ranges.push({ from, to: cut })
    from = cut + 1
  }
  if (max >= from) ranges.push({ from, to: null })
  return ranges
}

/** The class (0..4) of a count among the ranges of villageBreaks. */
export function villageClass(ranges, count) {
  const index = ranges.findIndex((range) => count >= range.from && (range.to === null || count <= range.to))
  return index < 0 ? 0 : index
}

/** The cases as GeoJSON points, with the marker image of each. */
/** The municipality building {lng, lat, emri} (STEP 37): where every map starts and every route
    begins. From the map data (komuna, the OSM townhall); the town centre if an old answer lacks it. */
export function komuna(places) {
  const [lng, lat] = places?.komuna?.qendra ?? places?.qendra ?? []
  return lng == null ? null : { lng, lat, emri: places?.komuna?.emri ?? '' }
}

export function caseFeatures(cases) {
  return {
    type: 'FeatureCollection',
    features: cases.map((c) => {
      const group = statusGroup(c.status)
      return {
        type: 'Feature',
        id: c.id,
        geometry: { type: 'Point', coordinates: [c.lng, c.lat] },
        properties: { id: c.id, grupi: group, ikona: markerId(group, c.nenkategoria, c.perafert) },
      }
    }),
  }
}
