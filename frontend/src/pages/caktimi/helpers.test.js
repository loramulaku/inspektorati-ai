import { describe, expect, it } from 'vitest'
import { fullName, inspectorState, pickList, returnMark, shortDate, todayIso } from './helpers'

const person = (id, extra = {}) => ({ id, emri: `E${id}`, mbiemri: `M${id}`, aktiv: true, pushimi: null, ...extra })

describe('fullName', () => {
  it('joins first and last name', () => {
    expect(fullName(person(1))).toBe('E1 M1')
    expect(fullName(null)).toBe('')
  })
})

describe('dates', () => {
  it('gives today as an <input type="date"> value', () => {
    expect(todayIso(new Date(2026, 10, 5))).toBe('2026-11-05')
  })

  it('shows an ISO date as DD.MM.YYYY', () => {
    expect(shortDate('2026-11-10')).toBe('10.11.2026')
    expect(shortDate(null)).toBe('—')
  })
})

describe('inspectorState', () => {
  it('tells working, on leave and inactive apart', () => {
    expect(inspectorState(person(1))).toBe('working')
    expect(inspectorState(person(1, { pushimi: { id: 9 } }))).toBe('leave')
    expect(inspectorState(person(1, { aktiv: false, pushimi: { id: 9 } }))).toBe('inactive')
  })
})

describe('returnMark', () => {
  it('has no mark while the inspector is not back', () => {
    expect(returnMark({ data_reale_kthimit: null, ne_kohe: null })).toBeNull()
  })

  it('ticks an on-time return and warns on a late one', () => {
    expect(returnMark({ data_reale_kthimit: '2026-11-10', ne_kohe: true })).toEqual({ tone: 'green', key: 'leave.onTime', symbol: '✓' })
    expect(returnMark({ data_reale_kthimit: '2026-11-12', ne_kohe: false })).toEqual({ tone: 'amber', key: 'leave.late', symbol: '⚠' })
  })
})

describe('pickList', () => {
  it('lists the proposed inspector first, then the others in order', () => {
    const available = [person(1), person(2), person(3)]
    expect(pickList(available, person(2)).map((i) => i.id)).toEqual([2, 1, 3])
    expect(pickList(available, null).map((i) => i.id)).toEqual([1, 2, 3])
  })
})
