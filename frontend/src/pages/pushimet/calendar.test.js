import { describe, expect, it } from 'vitest'
import {
  MAX_LANES,
  addDays,
  agenda,
  autoLateDays,
  coversDay,
  dayMonth,
  isWeekend,
  lateDays,
  leaveSegments,
  leaveStatus,
  leavesOnDay,
  monthGrid,
  monthWeeks,
  parseMonth,
  returnDay,
  shiftMonth,
  weekBars,
  weekLayout,
} from './calendar'

let nextId = 1
const leave = (start, planned, actual = null, extra = {}) => ({
  id: nextId++,
  inspektori: 'Bedredin Mulaku',
  data_fillimit: start,
  data_parashikuar_kthimit: planned,
  data_reale_kthimit: actual,
  ...extra,
})

const NOVEMBER = { year: 2026, month: 11 }

describe('the month grid', () => {
  it('has 6 weeks of 7 days, Monday first, starting on or before the 1st', () => {
    const grid = monthGrid(NOVEMBER)
    expect(grid).toHaveLength(6)
    expect(grid.every((week) => week.length === 7)).toBe(true)
    expect(grid[0][0]).toBe('2026-10-26') // 1 Nov 2026 is a Sunday: its week starts Monday 26 Oct
    expect(grid[0][6]).toBe('2026-11-01')
    expect(grid[5][6]).toBe('2026-12-06')
    expect(monthGrid({ year: 2026, month: 6 })[0][0]).toBe('2026-06-01') // 1 June 2026 is a Monday
  })

  it('shows only the weeks with a day of the month (STEP 42: bigger rows)', () => {
    expect(monthWeeks(NOVEMBER)).toHaveLength(6) // 26 Oct – 6 Dec: the 6th week holds 30 Nov
    const december = monthWeeks({ year: 2026, month: 12 })
    expect(december).toHaveLength(5)
    expect(december[4]).toEqual(['2026-12-28', '2026-12-29', '2026-12-30', '2026-12-31', '2027-01-01', '2027-01-02', '2027-01-03'])
    expect(monthWeeks({ year: 2027, month: 2 })).toHaveLength(4) // 1 Feb 2027 is a Monday, 28 days
    expect(monthWeeks({ year: 2026, month: 3 }).flat().filter((day) => day.startsWith('2026-03'))).toHaveLength(31)
  })

  it('knows weekends, months and short dates', () => {
    expect([isWeekend('2026-11-28'), isWeekend('2026-11-29'), isWeekend('2026-11-30')]).toEqual([true, true, false])
    expect(shiftMonth({ year: 2026, month: 12 }, 1)).toEqual({ year: 2027, month: 1 })
    expect(shiftMonth({ year: 2026, month: 1 }, -1)).toEqual({ year: 2025, month: 12 })
    expect(parseMonth('2026-11')).toEqual(NOVEMBER)
    expect(parseMonth('2026-13')).toBeNull()
    expect(parseMonth('dje')).toBeNull()
    expect(dayMonth('2026-11-30')).toBe('30.11')
    expect(addDays('2026-11-30', 2)).toBe('2026-12-02')
  })
})

describe('the status of a leave (today = 2026-12-02)', () => {
  const today = '2026-12-02'

  it('planned, on leave, overdue, back on time, back late', () => {
    expect(leaveStatus(leave('2026-12-10', '2026-12-15'), today)).toBe('planned')
    expect(leaveStatus(leave('2026-11-28', '2026-12-05'), today)).toBe('onLeave')
    expect(leaveStatus(leave('2026-11-25', '2026-12-02'), today)).toBe('onLeave') // back today: not late yet
    expect(leaveStatus(leave('2026-11-20', '2026-11-30'), today)).toBe('overdue')
    expect(leaveStatus(leave('2026-11-20', '2026-11-30', '2026-11-30'), today)).toBe('returned')
    expect(leaveStatus(leave('2026-11-20', '2026-11-30', '2026-11-27'), today)).toBe('returned') // early
    expect(leaveStatus(leave('2026-11-20', '2026-11-30', '2026-12-02'), today)).toBe('late')
  })

  it('counts late days like the backend: planned 30.11, back 02.12 → 2', () => {
    expect(lateDays(leave('2026-11-20', '2026-11-30', '2026-12-02'), today)).toBe(2)
    expect(lateDays(leave('2026-11-20', '2026-11-30'), today)).toBe(2) // overdue: 30.11 and 01.12 so far
    expect(lateDays(leave('2026-11-20', '2026-11-30', '2026-11-30'), today)).toBe(0)
    expect(lateDays(leave('2026-11-28', '2026-12-05'), today)).toBe(0)
  })
})

describe('the parts of a bar', () => {
  const today = '2026-12-02'

  it('covers the start .. the day before the return, which is marked', () => {
    const open = leave('2026-11-23', '2026-11-30')
    expect(leaveSegments(open, '2026-11-25')).toEqual([{ kind: 'main', from: '2026-11-23', to: '2026-11-29' }])
    expect(returnDay(open)).toBe('2026-11-30')
    expect(coversDay(open, '2026-11-29', '2026-11-25')).toBe(true)
    expect(coversDay(open, '2026-11-30', '2026-11-25')).toBe(false) // the return day is a working day
  })

  it('a late return continues in red until the day before the actual return', () => {
    expect(leaveSegments(leave('2026-11-23', '2026-11-30', '2026-12-02'), today)).toEqual([
      { kind: 'main', from: '2026-11-23', to: '2026-11-29' },
      { kind: 'late', from: '2026-11-30', to: '2026-12-01' },
    ])
  })

  it('an overdue leave continues until yesterday', () => {
    expect(leaveSegments(leave('2026-11-23', '2026-11-30'), today)).toEqual([
      { kind: 'main', from: '2026-11-23', to: '2026-11-29' },
      { kind: 'overdue', from: '2026-11-30', to: '2026-12-01' },
    ])
  })

  it('an early return ends the bar the day before it; a one-day leave keeps one day', () => {
    const early = leave('2026-11-23', '2026-11-30', '2026-11-26')
    expect(leaveSegments(early, today)).toEqual([{ kind: 'main', from: '2026-11-23', to: '2026-11-25' }])
    expect(returnDay(early)).toBe('2026-11-26')
    expect(leaveSegments(leave('2026-11-23', '2026-11-23'), '2026-11-20')).toEqual([{ kind: 'main', from: '2026-11-23', to: '2026-11-23' }])
  })
})

describe('the bars of a week row', () => {
  const today = '2026-11-15'
  const weeks = monthGrid(NOVEMBER)

  it('a leave across two weeks and two months is cut per week row', () => {
    const long = leave('2026-11-27', '2026-12-08') // Fri 27.11 → Mon 07.12, back Tue 08.12
    const lastNovemberWeek = weeks[5] // 30.11 – 06.12
    const before = weekBars([long], weeks[4], today).bars[0] // 23.11 – 29.11
    expect(before).toMatchObject({ start: 4, end: 6, fromBefore: false, toAfter: true, returnCol: null })
    const after = weekBars([long], lastNovemberWeek, today).bars[0]
    expect(after).toMatchObject({ start: 0, end: 6, fromBefore: true, toAfter: true })
    const december = monthGrid({ year: 2026, month: 12 })[1] // 07.12 – 13.12
    expect(weekBars([long], december, today).bars[0]).toMatchObject({ start: 0, end: 0, returnCol: 1, reach: 1 })
  })

  it('the late part keeps its columns', () => {
    const late = leave('2026-11-23', '2026-11-26', '2026-11-28')
    const bar = weekBars([late], weeks[4], '2026-12-02').bars[0]
    expect(bar.segments).toEqual([
      { kind: 'main', start: 0, end: 2 },
      { kind: 'late', start: 3, end: 4 },
    ])
    expect(bar.returnCol).toBe(5)
  })

  it('a bar that ended the week before still shows its ↩ day', () => {
    const endsSunday = leave('2026-11-23', '2026-11-30') // last day Sun 29.11, back Mon 30.11
    const { bars } = weekBars([endsSunday], weeks[5], today)
    expect(bars).toHaveLength(1)
    expect(bars[0]).toMatchObject({ drawn: false, returnCol: 0, segments: [] })
  })

  it('stacks bars in lanes; those past the lanes that fit are counted, not drawn', () => {
    const same = Array.from({ length: 5 }, () => leave('2026-11-16', '2026-11-19'))
    const later = leave('2026-11-20', '2026-11-22') // after the first ones' ↩ day: reuses lane 0
    const { bars, hidden } = weekBars([...same, later], weeks[3], today, 3) // 16.11 – 22.11
    expect(bars.map((b) => b.lane)).toEqual([0, 1, 2, 0])
    expect(hidden).toEqual([2, 2, 2, 0, 0, 0, 0])
    expect(leavesOnDay([...same, later], '2026-11-17', today)).toHaveLength(5)
  })

  it('a shorter row draws fewer lanes and counts the rest (STEP 34: the month fills the page)', () => {
    const same = Array.from({ length: 3 }, () => leave('2026-11-16', '2026-11-19'))
    const { bars, hidden } = weekBars(same, weeks[3], today, 1)
    expect(bars.map((b) => b.lane)).toEqual([0])
    expect(hidden).toEqual([2, 2, 2, 0, 0, 0, 0]) // back on the 19th: away 16–18
  })
})

describe('a week shows every leave that fits (STEP 42)', () => {
  const today = '2026-11-15'
  const weeks = monthGrid(NOVEMBER)
  const sizes = { head: 26, lane: 22, more: 18 }
  const eight = Array.from({ length: 8 }, () => leave('2026-11-16', '2026-11-19'))

  it('has no fixed limit of three any more', () => {
    expect(MAX_LANES).toBeGreaterThan(3)
    const { bars, hidden } = weekBars(eight, weeks[3], today)
    expect(bars).toHaveLength(8)
    expect(hidden.every((count) => count === 0)).toBe(true)
  })

  it('draws all of them when the row is tall enough, with no "+N"', () => {
    const row = 26 + 2 + 8 * 22 // the day number + 8 bars
    const { bars, hidden, lanes } = weekLayout(eight, weeks[3], today, row, sizes)
    expect(bars).toHaveLength(8)
    expect(lanes).toBe(8)
    expect(hidden).toEqual([0, 0, 0, 0, 0, 0, 0])
  })

  it('in a shorter row draws the ones that fit and keeps a line for "+N të tjerë"', () => {
    const row = 26 + 2 * 22 + 18 + 5 // room for two bars and the "+N" line
    const { bars, hidden, lanes } = weekLayout(eight, weeks[3], today, row, sizes)
    expect(lanes).toBe(2)
    expect(bars.map((b) => b.lane)).toEqual([0, 1])
    expect(hidden).toEqual([6, 6, 6, 0, 0, 0, 0]) // back on the 19th: away 16–18
  })

  it('uses the "+N" line for a bar when nobody is left over', () => {
    const three = eight.slice(0, 3)
    const row = 26 + 2 + 3 * 22 // three bars fit only without the "+N" line
    const { bars, hidden, lanes } = weekLayout(three, weeks[3], today, row, sizes)
    expect(lanes).toBe(3)
    expect(bars).toHaveLength(3)
    expect(hidden.every((count) => count === 0)).toBe(true)
  })

  it('with "+N" next to the day number (more: 0) a crowded row keeps every line for a bar', () => {
    const row = 26 + 2 + 2 * 22 // two bars: the calendar at 1366×768 in a month of six weeks
    const { bars, hidden, lanes } = weekLayout(eight, weeks[3], today, row, { ...sizes, more: 0 })
    expect(lanes).toBe(2)
    expect(bars).toHaveLength(2)
    expect(hidden).toEqual([6, 6, 6, 0, 0, 0, 0])
    expect(weekLayout(eight, weeks[3], today, row, sizes).lanes).toBe(1) // a "+N" line of its own costs a bar
  })

  it('a row with no room for a bar still counts everyone ("+8 të tjerë")', () => {
    const { bars, hidden } = weekLayout(eight, weeks[3], today, 30, sizes)
    expect(bars).toHaveLength(0)
    expect(hidden).toEqual([8, 8, 8, 0, 0, 0, 0])
  })
})

describe('the phone agenda', () => {
  it('lists the days of the month with somebody away, each with their leaves', () => {
    const a = leave('2026-11-29', '2026-12-02')
    const b = leave('2026-11-30', '2026-12-01')
    const groups = agenda([a, b], NOVEMBER, '2026-11-15')
    expect(groups.map((g) => g.day)).toEqual(['2026-11-29', '2026-11-30']) // December days are not listed
    expect(groups[1].leaves).toEqual([a, b])
  })
})

describe('the automatic late note', () => {
  it('is recognised (to be translated); a director note is not', () => {
    expect(autoLateDays('Kthim me vonesë: 2 ditë')).toBe(2)
    expect(autoLateDays('Pa njoftim paraprak')).toBeNull()
    expect(autoLateDays(null)).toBeNull()
  })
})
