import { describe, expect, it } from 'vitest'
import i18n from '../../i18n'
import {
  addDaysIso,
  cellMark,
  figureGroups,
  figureLabel,
  figureTableRows,
  missingByInspector,
  periodDay,
  periodText,
  pickerValue,
  years,
} from './helpers'

describe('the period picker', () => {
  it('sends a day of the week, the first day of the half-year or of the year', () => {
    expect(periodDay('javor', { day: '2026-11-25', year: 2026, half: 'h2' })).toBe('2026-11-25')
    expect(periodDay('gjashtemujor', { day: '2026-11-25', year: 2026, half: 'h1' })).toBe('2026-01-01')
    expect(periodDay('gjashtemujor', { day: '2026-11-25', year: 2025, half: 'h2' })).toBe('2025-07-01')
    expect(periodDay('vjetor', { day: '2026-11-25', year: 2024, half: 'h1' })).toBe('2024-01-01')
  })

  it('starts from a day: its week, its half-year and its year', () => {
    expect(pickerValue('2026-06-30')).toEqual({ day: '2026-06-30', year: 2026, half: 'h1' })
    expect(pickerValue('2026-07-01')).toEqual({ day: '2026-07-01', year: 2026, half: 'h2' })
    expect(years('2026-12-18', 3)).toEqual([2026, 2025, 2024])
  })

  it('counts days across months and years', () => {
    expect(addDaysIso('2026-11-23', 6)).toBe('2026-11-29')
    expect(addDaysIso('2026-12-28', 6)).toBe('2027-01-03')
  })

  it('writes a period as dd.mm.yyyy – dd.mm.yyyy', () => {
    expect(periodText(i18n.getFixedT('sq'), '2026-11-23', '2026-11-27')).toBe('23.11.2026 – 27.11.2026')
  })
})

describe('the figures', () => {
  const rows = [
    { kodi: 'inspektime', grupi_kodi: 'llojet', emri: 'Gjithsej inspektime' },
    { kodi: 'planifikuara', grupi_kodi: 'llojet', emri: 'Të planifikuara' },
    { kodi: 'nenkategori:3', grupi_kodi: 'lendet', emri: 'Tregje' },
    { kodi: 'masa:2', grupi_kodi: 'masat', emri: 'Afat' },
  ]

  it('are grouped as on the printed report', () => {
    expect(figureGroups(rows).map((g) => [g.code, g.rows.length])).toEqual([['llojet', 2], ['lendet', 1], ['masat', 1]])
  })

  it('give the table one unique key per line, even when a group and its row share a code (STEP 42)', () => {
    // as the server sends them: the group "procesverbale" holds the row "procesverbale"
    const real = [
      { kodi: 'inspektime', grupi_kodi: 'llojet' },
      { kodi: 'procesverbale', grupi_kodi: 'procesverbale' },
      { kodi: 'masa:1', grupi_kodi: 'masat' },
    ]
    const lines = figureTableRows(real)
    expect(lines.map((l) => [l.kind, l.code ?? l.row.kodi])).toEqual([
      ['group', 'llojet'], ['row', 'inspektime'], ['group', 'procesverbale'], ['row', 'procesverbale'], ['group', 'masat'], ['row', 'masa:1'],
    ])
    const keys = lines.map((l) => l.key)
    expect(new Set(keys).size).toBe(keys.length)
    // a group that comes back later (rows out of order) is a second heading with its own key
    const again = figureTableRows([...real, { kodi: 'urdhera', grupi_kodi: 'llojet' }]).map((l) => l.key)
    expect(new Set(again).size).toBe(again.length)
  })

  it('translate the fixed rows and show the names from the database as they are', () => {
    const en = i18n.getFixedT('en')
    expect(rows.map((r) => figureLabel(en, r))).toEqual(['All inspections', 'Planned', 'Tregje', 'Afat'])
    expect(figureLabel(i18n.getFixedT('sr'), rows[0])).toBe('Ukupno inspekcija')
  })
})

describe('the weekly cells and the missing weeks', () => {
  it('a cell written by the system is a suggestion until the inspector edits it', () => {
    const row = { sugjeruar: ['veprimi', 'hapi_pasues'], ndryshuar: ['hapi_pasues'] }
    expect(cellMark(row, 'veprimi')).toBe('suggested')
    expect(cellMark(row, 'hapi_pasues')).toBe('edited')
    expect(cellMark(row, 'data')).toBe('')
  })

  it('lists the missing weeks per inspector', () => {
    const missing = [
      { nga: '2026-11-16', deri: '2026-11-20', inspektori: { id: 1, emri: 'Vjollca Mulaku' } },
      { nga: '2026-11-23', deri: '2026-11-27', inspektori: { id: 2, emri: 'Driton Hoxha' } },
      { nga: '2026-11-30', deri: '2026-12-04', inspektori: { id: 1, emri: 'Vjollca Mulaku' } },
    ]
    expect(missingByInspector(missing).map((p) => [p.name, p.weeks.length])).toEqual([['Vjollca Mulaku', 2], ['Driton Hoxha', 1]])
  })
})
