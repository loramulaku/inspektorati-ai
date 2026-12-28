import { describe, expect, it } from 'vitest'
import { findPlaces, STREET_ZOOM, VILLAGE_ZOOM } from './placeSearch'

const village = (emri, qendra, extra = {}) => ({ properties: { emri, qendra, emrat: [], ...extra } })
const street = (emri, fshati, mesi) => ({ properties: { emri, fshati, mesi, emrat: [] } })

const PLACES = {
  fshatrat: { features: [
    village('Pantinë', [20.93, 42.85], { emri_sr: 'Pantina' }),
    village('Akrashticë', [20.89, 42.82], { emri_sr: 'Okraštica', emrat: ['Okraštica', 'Окраштица'] }),
    village('Vushtrri', [20.97, 42.82]),
  ] },
  rruget: { features: [
    street('Rruga e Çarshisë', 'Vushtrri', [20.97, 42.83]),
    street('Rruga e Çarshisë', 'Vushtrri', [20.971, 42.831]), // another piece of the same street
    street('Pantina e Re', 'Pantinë', [20.94, 42.86]),
    street('Dëshmorët', 'Vushtrri', [20.96, 42.82]),
  ] },
}

describe('the places of the map search (STEP 39)', () => {
  it('finds a village by any of its names, without the accents', () => {
    expect(findPlaces(PLACES, 'pantine')[0]).toEqual({ kind: 'fshat', name: 'Pantinë', village: null, lng: 20.93, lat: 42.85, zoom: VILLAGE_ZOOM })
    expect(findPlaces(PLACES, 'okrastica').map((p) => p.name)).toEqual(['Akrashticë'])
    expect(findPlaces(PLACES, 'ОКРАШ').map((p) => p.name)).toEqual(['Akrashticë'])
  })

  it('finds a street once, with its village and middle point', () => {
    expect(findPlaces(PLACES, 'carshise')).toEqual([
      { kind: 'rruge', name: 'Rruga e Çarshisë', village: 'Vushtrri', lng: 20.97, lat: 42.83, zoom: STREET_ZOOM },
    ])
  })

  it('puts the start of a name first, villages before streets', () => {
    expect(findPlaces(PLACES, 'pant').map((p) => [p.kind, p.name])).toEqual([['fshat', 'Pantinë'], ['rruge', 'Pantina e Re']])
    expect(findPlaces(PLACES, 'desh').map((p) => p.name)).toEqual(['Dëshmorët'])
  })

  it('needs two letters and stays within the limit', () => {
    expect(findPlaces(PLACES, 'a')).toEqual([])
    expect(findPlaces(PLACES, 'ru', 1)).toHaveLength(1)
    expect(findPlaces(null, 'pantine')).toEqual([])
    expect(findPlaces(PLACES, 'prizren')).toEqual([])
  })
})
