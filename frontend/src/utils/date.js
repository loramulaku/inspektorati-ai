import i18n from '../i18n'

/** Long date for subtitles in the chosen language, e.g. "e mërkurë, 30 tetor" (spec 7.2). */
export function longDate(date = new Date()) {
  const weekdays = i18n.t('dates.weekdays', { returnObjects: true })
  const months = i18n.t('dates.months', { returnObjects: true })
  return `${weekdays[date.getDay()]}, ${date.getDate()} ${months[date.getMonth()]}`
}

/** Full date + time, e.g. "30.10.2026 10:24" (spec 7.2). */
export function dateTime(value) {
  if (!value) return '—'
  const date = new Date(value)
  const pad = (n) => String(n).padStart(2, '0')
  return `${pad(date.getDate())}.${pad(date.getMonth() + 1)}.${date.getFullYear()} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

/** The day in the user's time zone as YYYY-MM-DD (toISOString is UTC: just after midnight in Kosovo it
    would still say yesterday). */
export function localDay(now = new Date()) {
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
}
