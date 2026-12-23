import { describe, expect, it } from 'vitest'
import { fullName, inspectorState, leaveDatesProblem, pickList, shortDate, todayIso } from './helpers'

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

describe('pickList', () => {
  it('lists the proposed inspector first, then the others in order', () => {
    const available = [person(1), person(2), person(3)]
    expect(pickList(available, person(2)).map((i) => i.id)).toEqual([2, 1, 3])
    expect(pickList(available, null).map((i) => i.id)).toEqual([1, 2, 3])
  })
})

describe('leaveDatesProblem (STEP 36)', () => {
  const today = '2026-12-23'
  const form = (start, back) => ({ data_fillimit: start, data_parashikuar_kthimit: back })
  it('refuses a leave that starts in the past', () => {
    expect(leaveDatesProblem(form('2026-12-22', '2026-12-30'), today)).toBe('leave.startPast')
  })
  it('wants the return after the start (the return day is the first day back)', () => {
    expect(leaveDatesProblem(form('2026-12-23', '2026-12-23'), today)).toBe('leave.returnAfterStart')
    expect(leaveDatesProblem(form('2026-12-28', '2026-12-24'), today)).toBe('leave.returnAfterStart')
  })
  it('accepts today or later with a later return, and says nothing while a field is empty', () => {
    expect(leaveDatesProblem(form('2026-12-23', '2026-12-24'), today)).toBeNull()
    expect(leaveDatesProblem(form('2027-01-04', '2027-01-15'), today)).toBeNull()
    expect(leaveDatesProblem(form('', ''), today)).toBeNull()
    expect(leaveDatesProblem(form('2026-12-24', ''), today)).toBeNull()
  })
})
