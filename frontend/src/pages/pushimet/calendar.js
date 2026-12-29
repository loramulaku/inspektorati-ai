/* The leave calendar's date logic (STEP 29), pure and tested with Vitest.

   Date rule: data_parashikuar_kthimit is the planned RETURN day, the first day back at work. A leave
   covers data_fillimit .. the day before its return. Late days run from the planned return to the day
   before the actual one: planned 30.11, back 02.12 → 30.11 and 01.12 = 2 days late (the backend's
   evaluate_return counts the same). Dates are "YYYY-MM-DD" strings; the math uses UTC day numbers,
   so it never shifts with the time zone or summer time. */

const DAY_MS = 86400000

/** "2026-11-30" → a day number (days since 1970-01-01). */
export function dayNumber(iso) {
  const [year, month, day] = iso.split('-').map(Number)
  return Date.UTC(year, month - 1, day) / DAY_MS
}

/** A day number → "2026-11-30". */
export function isoDay(number) {
  return new Date(number * DAY_MS).toISOString().slice(0, 10)
}

export function addDays(iso, days) {
  return isoDay(dayNumber(iso) + days)
}

/** 0 = Monday … 6 = Sunday. */
export function weekdayIndex(iso) {
  return (new Date(dayNumber(iso) * DAY_MS).getUTCDay() + 6) % 7
}

export function isWeekend(iso) {
  return weekdayIndex(iso) >= 5
}

/** "2026-11-30" → "30.11" (the bar's return date). */
export function dayMonth(iso) {
  const [, month, day] = iso.split('-')
  return `${day}.${month}`
}

/** The month shown: { year, month (1-12) } from "2026-11" or "2026-11-30"; anything else → null. */
export function parseMonth(value) {
  const match = /^(\d{4})-(\d{2})/.exec(value ?? '')
  if (!match) return null
  const month = Number(match[2])
  return month >= 1 && month <= 12 ? { year: Number(match[1]), month } : null
}

export function monthKey({ year, month }) {
  return `${year}-${String(month).padStart(2, '0')}`
}

export function shiftMonth({ year, month }, by) {
  const index = year * 12 + (month - 1) + by
  return { year: Math.floor(index / 12), month: (index % 12) + 1 }
}

/** The grid of a month: 6 weeks of 7 days, Monday first, starting on or before the 1st. */
export function monthGrid({ year, month }) {
  const first = `${monthKey({ year, month })}-01`
  const start = dayNumber(first) - weekdayIndex(first)
  return Array.from({ length: 6 }, (_, week) => Array.from({ length: 7 }, (_, day) => isoDay(start + week * 7 + day)))
}

/** STEP 42: only the weeks that hold a day of the month (4 to 6), so the month's rows get all the height. */
export function monthWeeks(month) {
  const prefix = monthKey(month)
  return monthGrid(month).filter((week) => week.some((day) => day.startsWith(prefix)))
}

// --- one leave ----------------------------------------------------------------------------------------

/** 'planned' | 'onLeave' | 'overdue' (return day passed, no return recorded) | 'returned' | 'late'. */
export function leaveStatus(leave, today) {
  if (leave.data_reale_kthimit) {
    return leave.data_reale_kthimit > leave.data_parashikuar_kthimit ? 'late' : 'returned'
  }
  if (today < leave.data_fillimit) return 'planned'
  if (today > leave.data_parashikuar_kthimit) return 'overdue'
  return 'onLeave'
}

/** Days late: planned return → the day before the actual return, or → yesterday while not back. */
export function lateDays(leave, today) {
  const planned = dayNumber(leave.data_parashikuar_kthimit)
  const until = leave.data_reale_kthimit ? dayNumber(leave.data_reale_kthimit) : dayNumber(today)
  return Math.max(0, until - planned)
}

/** The day marked ↩: the actual return once recorded, else the planned one. */
export function returnDay(leave) {
  return leave.data_reale_kthimit ?? leave.data_parashikuar_kthimit
}

/** The parts of a leave's bar, in order: { kind: 'main' | 'late' | 'overdue', from, to } (inclusive).
    late = after the planned return until the day before the actual one; overdue = the same while not
    back yet (until yesterday). An early return ends the bar the day before it. */
export function leaveSegments(leave, today) {
  const start = leave.data_fillimit
  const planned = leave.data_parashikuar_kthimit
  const status = leaveStatus(leave, today)
  const segments = []
  const add = (kind, from, to) => {
    if (from <= to) segments.push({ kind, from, to })
  }
  if (status === 'returned') {
    add('main', start, addDays(leave.data_reale_kthimit, -1))
  } else {
    add('main', start, addDays(planned, -1))
    if (status === 'late') add('late', planned, addDays(leave.data_reale_kthimit, -1))
    if (status === 'overdue') add('overdue', planned, addDays(today, -1))
  }
  // a leave that ends the day it starts still gets a one-day bar, so it can be seen and opened
  return segments.length ? segments : [{ kind: 'main', from: start, to: start }]
}

/** Is the inspector away on `day` (a day of the bar, not the return day)? */
export function coversDay(leave, day, today) {
  return leaveSegments(leave, today).some((s) => s.from <= day && day <= s.to)
}

// --- a week row -------------------------------------------------------------------------------------

// STEP 42: no fixed limit any more (before: 3): a week shows as many bars as its row has room for; this cap only
// keeps a huge screen from drawing an endless column
export const MAX_LANES = 30

/** The bars of one week row: each leave seen that week, clipped to it, with its parts as columns
    (0 = Monday) and the ↩ return day when it falls in the week. Bars are stacked in lanes; lane
    >= maxLanes is not drawn and `hidden[col]` counts those per day ("+N të tjerë"). maxLanes
    follows the height of the row (STEP 34: the month fills the page), at most MAX_LANES. */
export function weekBars(leaves, week, today, maxLanes = MAX_LANES) {
  const first = week[0]
  const last = week[6]
  const col = (iso) => dayNumber(iso) - dayNumber(first)
  const bars = []
  for (const leave of leaves) {
    const segments = leaveSegments(leave, today)
    const from = segments[0].from
    const to = segments[segments.length - 1].to
    const back = returnDay(leave)
    const reach = back > to ? back : to // the ↩ day takes a place in the lane too
    if (reach < first || from > last) continue
    const clip = (iso) => Math.min(6, Math.max(0, col(iso)))
    bars.push({
      leave,
      status: leaveStatus(leave, today),
      start: clip(from),
      end: clip(to),
      reach: clip(reach),
      drawn: to >= first && from <= last, // false: only its ↩ day is in this week
      fromBefore: from < first,
      toAfter: to > last,
      returnCol: back >= first && back <= last ? col(back) : null,
      segments: segments
        .filter((s) => s.to >= first && s.from <= last)
        .map((s) => ({ kind: s.kind, start: clip(s.from), end: clip(s.to) })),
    })
  }
  bars.sort((a, b) => a.start - b.start || b.reach - a.reach || a.leave.id - b.leave.id)
  const lanes = []
  for (const bar of bars) {
    let lane = lanes.findIndex((busyUntil) => busyUntil < bar.start)
    if (lane === -1) lane = lanes.length
    lanes[lane] = bar.reach
    bar.lane = lane
  }
  const hidden = Array(7).fill(0)
  for (const bar of bars) {
    if (bar.lane < maxLanes || !bar.drawn) continue
    for (let day = bar.start; day <= bar.end; day += 1) hidden[day] += 1
  }
  return { bars: bars.filter((bar) => bar.lane < maxLanes), hidden }
}

/** STEP 42: the bars of a week row `rowPx` tall, as many as fit. Every leave is drawn when they all fit
    (the row's whole height after the day number: `head` px, `lane` px a bar); only when they do not, the last
    line is kept for "+N të tjerë" (`more` px; 0 when "+N" sits elsewhere, e.g. next to the day number) and a day
    counts the ones not drawn. → {bars, hidden, lanes} */
export function weekLayout(leaves, week, today, rowPx, { head = 26, lane = 22, more = 18 } = {}) {
  const fitAll = Math.max(0, Math.min(MAX_LANES, Math.floor((rowPx - head - 2) / lane)))
  const all = weekBars(leaves, week, today, fitAll)
  if (all.hidden.every((count) => count === 0)) return { ...all, lanes: fitAll }
  const withMore = more > 0 ? Math.max(0, Math.min(MAX_LANES, Math.floor((rowPx - head - more) / lane))) : fitAll
  return { ...weekBars(leaves, week, today, withMore), lanes: withMore }
}

/** The leaves the inspector is away on `day` (the list behind "+N të tjerë"). */
export function leavesOnDay(leaves, day, today) {
  return leaves.filter((leave) => coversDay(leave, day, today))
}

/** The phone agenda: the days of the month with somebody away, each with its leaves. */
export function agenda(leaves, month, today) {
  const prefix = monthKey(month)
  return monthGrid(month)
    .flat()
    .filter((day) => day.startsWith(prefix))
    .map((day) => ({ day, leaves: leavesOnDay(leaves, day, today) }))
    .filter((group) => group.leaves.length > 0)
}

/** The automatic note of a late return, "Kthim me vonesë: 2 ditë" (stored in Albanian by the
    backend) → 2, so it can be shown in the chosen language; a director's own note → null. */
export function autoLateDays(note) {
  const match = /^Kthim me vonesë: (\d+) ditë$/.exec(note ?? '')
  return match ? Number(match[1]) : null
}
