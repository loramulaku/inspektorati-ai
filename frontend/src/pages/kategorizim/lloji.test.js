import { describe, expect, it } from 'vitest'
import { articleLabel, initialTypeChoice, sameAsConfirmed, typeBody, typeChange, validDays } from './lloji'

const TYPES = [
  { id: 1, emri: 'Afat i përgjithshëm (45 ditë)', afati_dite: 45 },
  { id: 2, emri: 'Ankesë (30 ditë)', afati_dite: 30 },
  { id: 3, emri: 'Kërkesë për qasje në dokumente publike / informatë', afati_dite: 7 },
]

const data = (overrides = {}) => ({
  aktuali: { lloji: TYPES[0], afati_dite: 45, konfirmuar: false, konfirmuar_nga: null, konfirmuar_at: null },
  sugjerimi: { lloji: TYPES[2], afati_dite: 7, besueshmeria: 0.9, verifiko: false, baza: null },
  llojet: TYPES,
  ...overrides,
})

describe('the submission type card (STEP 26)', () => {
  it('starts from the AI suggestion while the case is unconfirmed, else from the current values', () => {
    expect(initialTypeChoice(data())).toEqual({ lloji_id: '3', afati: '7' })
    const confirmed = data({ aktuali: { lloji: TYPES[1], afati_dite: 20, konfirmuar: true } })
    expect(initialTypeChoice(confirmed)).toEqual({ lloji_id: '2', afati: '20' })
    expect(initialTypeChoice(data({ sugjerimi: null }))).toEqual({ lloji_id: '1', afati: '45' })
    expect(initialTypeChoice(data({ sugjerimi: null, aktuali: { lloji: null, afati_dite: null, konfirmuar: false } })))
      .toEqual({ lloji_id: '', afati: '' })
  })

  it("picking a type brings its days; the days stay editable within 1..365", () => {
    expect(typeChange(TYPES, '2')).toEqual({ lloji_id: '2', afati: '30' })
    expect(validDays('1') && validDays('365') && validDays(20)).toBe(true)
    for (const bad of ['', '0', '366', '2.5', 'x', ' ']) expect(validDays(bad)).toBe(false)
  })

  it('sends only a complete choice, as numbers', () => {
    expect(typeBody({ lloji_id: '2', afati: '25' })).toEqual({ lloji_parashtreses_id: 2, afati_dite: 25 })
    expect(typeBody({ lloji_id: '', afati: '25' })).toBeNull()
    expect(typeBody({ lloji_id: '2', afati: '0' })).toBeNull()
  })

  it('has nothing to confirm only when already confirmed with the same values', () => {
    const confirmed = data({ aktuali: { lloji: TYPES[1], afati_dite: 30, konfirmuar: true } })
    expect(sameAsConfirmed(confirmed, { lloji_id: '2', afati: '30' })).toBe(true)
    expect(sameAsConfirmed(confirmed, { lloji_id: '2', afati: '31' })).toBe(false)
    expect(sameAsConfirmed(data(), { lloji_id: '1', afati: '45' })).toBe(false) // provisional: confirmable as is
  })

  it('names the law and the article of the legal basis', () => {
    expect(articleLabel({ ligji_numri: '05/L-031', neni: '127', ligji_titulli: 'LPPA' })).toBe('Ligji 05/L-031 · Neni 127')
    expect(articleLabel({ ligji_numri: '06/L-081', neni: null, ligji_titulli: 'Qasja' })).toBe('Ligji 06/L-081')
    expect(articleLabel({ ligji_numri: null, neni: null, ligji_titulli: 'Ligji X' })).toBe('Ligji X')
  })
})
