import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { markerId, statusGroup, subcategoryKey } from './constants'
import { activeFilterCount, directionsUrl, filterWords } from './format'
import {
  caseFeatures,
  komuna,
  inBounds,
  insideMunicipality,
  nearest,
  normalize,
  searchPlaces,
  villageAt,
  villageBreaks,
  villageClass,
  villageCounts,
} from './geo'
import { mapQuery } from './useMapCases'

/* The map's browser-side helpers (STEP 32), on the real generated data of backend/data/harta
   (the same files GET /harta/vendet serves). They mirror the backend's checks. */

const read = (name) => JSON.parse(readFileSync(new URL(`../../../../backend/data/harta/${name}`, import.meta.url), 'utf8'))
const fshatrat = read('fshatrat.geojson')
const PLACES = {
  kufiri: read('kufiri.geojson'),
  fshatrat,
  rruget: read('rruget.geojson'),
  qendra: fshatrat.features.find((f) => f.properties.emri === 'Vushtrri').properties.qendra,
}
const TOWN = { lng: 20.9675, lat: 42.8236 }
const PRISHTINA = { lng: 21.1655, lat: 42.6629 }
const NO_FILTERS = { nenkategorite: [], statuset: [], periudha: '', nga: '', deri: '', inspektori: '', fshati: '' }
const t = (key, params) => (params ? `${key}:${JSON.stringify(params)}` : key)

describe('point in the municipality', () => {
  it('the town is inside, Prishtina and invalid points are not', () => {
    expect(insideMunicipality(PLACES, TOWN.lng, TOWN.lat)).toBe(true)
    expect(insideMunicipality(PLACES, PRISHTINA.lng, PRISHTINA.lat)).toBe(false)
    expect(insideMunicipality(PLACES, NaN, 42.8)).toBe(false)
    expect(insideMunicipality(null, TOWN.lng, TOWN.lat)).toBe(false)
  })

  it('every village centre is inside, in its own village', () => {
    for (const feature of fshatrat.features) {
      const [lng, lat] = feature.properties.qendra
      expect(insideMunicipality(PLACES, lng, lat)).toBe(true)
      expect(villageAt(PLACES, lng, lat)).toBe(feature.properties.emri)
    }
  })
})

describe('the nearest place under the pin', () => {
  it('names the town and a street close by', () => {
    const found = nearest(PLACES, TOWN.lng, TOWN.lat)
    expect(found.fshati).toBe('Vushtrri')
    expect(found.rruga).toBeTruthy()
  })

  it('outside every village polygon it still names the closest village', () => {
    const found = nearest(PLACES, PRISHTINA.lng, PRISHTINA.lat)
    expect(fshatrat.features.map((f) => f.properties.emri)).toContain(found.fshati)
    expect(found.rruga).toBeNull()
  })
})

describe('normalize and the local search', () => {
  it('folds ë / ç, Serbian letters, case and punctuation', () => {
    expect(normalize('Pantinë')).toBe('pantine')
    expect(normalize('KARAÇË,')).toBe('karace')
    expect(normalize('Čačak Šabac Žabar Đakovo')).toBe('cacak sabac zabar djakovo')
  })

  it('finds a village written without ë', () => {
    const results = searchPlaces(PLACES, 'pantine')
    expect(results[0]).toMatchObject({ kind: 'fshati', emri: 'Pantinë' })
  })

  it('finds a street with its village, and needs every word', () => {
    const results = searchPlaces(PLACES, 'adem jashari')
    expect(results.some((r) => r.kind === 'rruga' && r.emri === 'Adem Jashari' && r.fshati === 'Vushtrri')).toBe(true)
    expect(searchPlaces(PLACES, 'adem zzz')).toEqual([])
    expect(searchPlaces(PLACES, '   ')).toEqual([])
  })

  it('keeps the list short', () => {
    expect(searchPlaces(PLACES, 'a').length).toBeLessThanOrEqual(8)
  })
})

describe('cases, villages and markers', () => {
  const cases = [
    { id: 1, numri: 'VU-1', status: 'e_re', nenkategoria: 'uje', perafert: false, lat: 42.82, lng: 20.96, vendbanimi: 'Vushtrri' },
    { id: 2, numri: 'VU-2', status: 'ne_terren', nenkategoria: 'uje', perafert: true, lat: 42.83, lng: 20.9, vendbanimi: 'Pantinë' },
    { id: 3, numri: 'VU-3', status: 'mbyllur', nenkategoria: 'mbeturina', perafert: false, lat: 42.821, lng: 20.961, vendbanimi: 'Vushtrri' },
  ]

  it('the status groups and subcategory keys', () => {
    expect(['e_re', 'ne_terren', 'mbyllur', 'anuluar'].map(statusGroup)).toEqual(['pritje', 'proces', 'mbyllur', 'anuluar'])
    expect(subcategoryKey('Ujë & Kanalizim')).toBe('uje')
    expect(subcategoryKey(null)).toBe('tjera')
  })

  it('an approximate case gets the hollow marker', () => {
    const features = caseFeatures(cases).features
    expect(features[0].properties.ikona).toBe(markerId('pritje', 'uje', false))
    expect(features[1].properties.ikona).toBe(markerId('proces', 'uje', true))
    expect(features[1].properties.ikona).not.toBe(markerId('proces', 'uje', false))
    expect(features[1].geometry.coordinates).toEqual([20.9, 42.83])
  })

  it('the cases in view', () => {
    expect(inBounds(cases, [[20.95, 42.81], [20.97, 42.825]]).map((c) => c.id)).toEqual([1, 3])
    expect(inBounds(cases, null)).toHaveLength(3)
  })

  it('counts per village with the most common subcategory', () => {
    const counts = villageCounts(cases)
    expect(counts.Vushtrri.count).toBe(2)
    expect(counts['Pantinë']).toMatchObject({ count: 1, top: 'uje' })
  })

  it('the village classes: 0, then ranges from the data', () => {
    const counts = Object.fromEntries([1, 2, 3, 5, 8, 13].map((n, i) => [`v${i}`, { count: n }]))
    const ranges = villageBreaks(counts)
    expect(ranges[0]).toEqual({ from: 0, to: 0 })
    expect(ranges.at(-1).to).toBeNull()
    expect(ranges.length).toBeLessThanOrEqual(5)
    expect(villageClass(ranges, 0)).toBe(0)
    expect(villageClass(ranges, 13)).toBe(ranges.length - 1)
    expect(villageBreaks({})).toEqual([{ from: 0, to: 0 }])
  })
})

describe('the filters', () => {
  it('as the API query, with repeated keys', () => {
    expect(mapQuery(NO_FILTERS)).toBe('')
    const query = new URLSearchParams(mapQuery({
      ...NO_FILTERS, nenkategorite: ['uje', 'parkim'], statuset: ['pritje'], periudha: 'custom', nga: '2026-11-01',
      deri: '2026-12-01', inspektori: '7', fshati: 'Pantinë',
    }))
    expect(query.getAll('nenkategoria')).toEqual(['uje', 'parkim'])
    expect(query.getAll('statusi')).toEqual(['pritje'])
    expect([query.get('periudha'), query.get('nga'), query.get('deri')]).toEqual(['custom', '2026-11-01', '2026-12-01'])
    expect([query.get('inspektori_id'), query.get('vendbanimi')]).toEqual(['7', 'Pantinë'])
  })

  it('the dates go only with a custom period', () => {
    const query = new URLSearchParams(mapQuery({ ...NO_FILTERS, periudha: '30d', nga: '2026-11-01' }))
    expect(query.get('periudha')).toBe('30d')
    expect(query.has('nga')).toBe(false)
  })

  it('counted and written in words for the print', () => {
    const filters = { ...NO_FILTERS, statuset: ['pritje', 'mbyllur'], periudha: '7d', inspektori: '7' }
    expect(activeFilterCount(filters)).toBe(4)
    const words = filterWords(t, filters, [{ id: 7, emri: 'Arta Krasniqi' }])
    expect(words).toEqual([
      'map.filters.status: map.groups.pritje, map.groups.mbyllur',
      'map.filters.period: map.periods.7d',
      'map.filters.inspector: Arta Krasniqi',
    ])
    expect(filterWords(t, NO_FILTERS, [])).toEqual([])
  })
})

describe('the municipality building and the route (STEP 37)', () => {
  it('every route starts at the municipality building and ends at the case', () => {
    expect(directionsUrl({ lat: 42.82199, lng: 20.96404 }, { lat: 42.8, lng: 20.9 }))
      .toBe('https://www.google.com/maps/dir/?api=1&origin=42.82199,20.96404&destination=42.8,20.9&travelmode=driving')
  })

  it('the map data gives the building; an old answer without it falls back to the town centre', () => {
    expect(komuna({ komuna: { emri: 'Komuna e Vushtrrisë', qendra: [20.96404, 42.82199] }, qendra: [20.9, 42.8] }))
      .toEqual({ lng: 20.96404, lat: 42.82199, emri: 'Komuna e Vushtrrisë' })
    expect(komuna({ qendra: [20.9, 42.8] })).toEqual({ lng: 20.9, lat: 42.8, emri: '' })
    expect(komuna(null)).toBeNull()
  })

  it('the building comes from the local OSM data (the townhall), not typed in', () => {
    const landmarks = JSON.parse(readFileSync(new URL('../../../../backend/data/harta/pikat_referimit.geojson', import.meta.url), 'utf-8'))
    const building = landmarks.features.find((f) => f.properties.emri === 'Komuna e Vushtrrisë')
    expect(building.properties.lloji).toBe('ndertese_publike')
    expect(building.geometry.coordinates).toEqual([20.96404, 42.82199])
  })
})
