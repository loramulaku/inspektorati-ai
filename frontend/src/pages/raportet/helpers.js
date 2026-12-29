/* Helpers of the work reports (STEP 30): the period picker, the labels of the figures and the
   marks of the weekly cells. The periods themselves are computed by the server. */
import { shortDate } from '../caktimi/helpers'

export const KINDS = ['javor', 'gjashtemujor', 'vjetor']
export const MANUAL_TYPES = ['inspektim', 'monitorim', 'percjellje', 'administrative', 'tjeter']
export const CELLS = ['subjekti_vendi', 'aktiviteti', 'veprimi', 'hapi_pasues']
export const EDITABLE = ['draft', 'kthyer']

/** A day as YYYY-MM-DD, n days after `iso` (UTC: no time-zone shift). */
export function addDaysIso(iso, days) {
  const date = new Date(`${iso}T00:00:00Z`)
  date.setUTCDate(date.getUTCDate() + days)
  return date.toISOString().slice(0, 10)
}

/** The day sent to the server for a picked period: any day of a week, or the first day of the half / year. */
export function periodDay(kind, { day, year, half }) {
  if (kind === 'javor') return day
  if (kind === 'gjashtemujor') return `${year}-${half === 'h2' ? '07' : '01'}-01`
  return `${year}-01-01`
}

/** The picker's starting value for a day: its week, its half-year, its year. */
export function pickerValue(iso) {
  return { day: iso, year: Number(iso.slice(0, 4)), half: Number(iso.slice(5, 7)) > 6 ? 'h2' : 'h1' }
}

/** The years offered by the picker: this year and the ones before. */
export function years(todayIso, count = 6) {
  const year = Number(todayIso.slice(0, 4))
  return Array.from({ length: count }, (_, index) => year - index)
}

/** "23.11.2026 – 27.11.2026". */
export function periodText(t, from, to) {
  return t('reports.periodText', { from: shortDate(from), to: shortDate(to) })
}

/** The label of a row of figures: translated for the fixed rows; a subcategory or a measure
    (names from the database: "nenkategori:3", "masa:2") as it is. */
export function figureLabel(t, row) {
  return row.kodi.includes(':') ? row.emri : t(`reports.rows.${row.kodi}`)
}

/** The rows of figures grouped as on the printed report: [{ code, rows }]. */
export function figureGroups(rows) {
  const groups = []
  for (const row of rows ?? []) {
    const last = groups[groups.length - 1]
    if (last && last.code === row.grupi_kodi) last.rows.push(row)
    else groups.push({ code: row.grupi_kodi, rows: [row] })
  }
  return groups
}

/** The figures table's body in order: each group's heading, then its rows, each with its own React key. A group
    and a row may share a code (the group "procesverbale" holds the row "procesverbale"), so the two kinds keep
    their keys apart: one key space made React warn of two children with the same key on every half-year and
    year report (STEP 42). */
export function figureTableRows(rows) {
  return figureGroups(rows).flatMap((group, index) => [
    { kind: 'group', key: `grupi-${index}-${group.code}`, code: group.code },
    ...group.rows.map((row) => ({ kind: 'row', key: `rreshti-${row.kodi}`, row })),
  ])
}

/** The missing weekly reports, per inspector: [{ name, weeks: [{nga, deri}] }]. */
export function missingByInspector(missing) {
  const people = []
  for (const week of missing ?? []) {
    const name = week.inspektori?.emri ?? ''
    let person = people.find((p) => p.name === name)
    if (!person) {
      person = { name, weeks: [] }
      people.push(person)
    }
    person.weeks.push(week)
  }
  return people
}

/** How a weekly cell is marked: 'suggested' (written by the system / AI, not yet checked), 'edited' or ''. */
export function cellMark(row, cell) {
  if (row.ndryshuar?.includes(cell)) return 'edited'
  if (row.sugjeruar?.includes(cell)) return 'suggested'
  return ''
}

/** The weekly rows can be changed (added, edited, removed) by the one who may edit the report. */
export function canEditRows(report) {
  return Boolean(report?.mund_te_ndryshohet) && report.lloji === 'javor'
}
