/* Pure helpers for the director's pages: case assignment and leave (tested with Vitest). */

export const LEAVE_TYPES = ['vjetor', 'mjekesor', 'tjeter']

export function fullName(person) {
  return person ? `${person.emri} ${person.mbiemri}` : ''
}

/** Today as YYYY-MM-DD in local time (the value of <input type="date">). */
export function todayIso(now = new Date()) {
  const pad = (n) => String(n).padStart(2, '0')
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
}

/** "2026-11-10" → "10.11.2026"; nothing → "—". */
export function shortDate(iso) {
  if (!iso) return '—'
  const [year, month, day] = iso.split('-')
  return `${day}.${month}.${year}`
}

/** An inspector's state on the leave page: 'inactive' | 'leave' | 'working'. */
export function inspectorState(inspector) {
  if (!inspector.aktiv) return 'inactive'
  if (inspector.pushimi) return 'leave'
  return 'working'
}

/** The return mark of a leave: null while not back, else on time (tick) or late (warning). */
export function returnMark(leave) {
  if (!leave.data_reale_kthimit) return null
  return leave.ne_kohe ? { tone: 'green', key: 'leave.onTime', symbol: '✓' } : { tone: 'amber', key: 'leave.late', symbol: '⚠' }
}

/** Who the director may pick with "Zgjidh tjetër": the available ones, the proposed one first. */
export function pickList(available, proposed) {
  if (!proposed) return available
  return [...available.filter((i) => i.id === proposed.id), ...available.filter((i) => i.id !== proposed.id)]
}
