import { dateTime } from '../../utils/date'

/* Small text helpers of the map page (STEP 32). */

/** "20.12.2026": the day of a case, without the time. */
export function day(value) {
  return value ? dateTime(value).split(' ')[0] : '—'
}

export function subcategoryText(t, key) {
  return t(`subcategories.${key}`)
}

/** Directions to the point (only opened on a click): the phone's own map app on Android (geo:),
    Google Maps elsewhere. */
export function navigationUrl({ lat, lng }, userAgent = navigator.userAgent) {
  if (/Android/i.test(userAgent)) return `geo:${lat},${lng}?q=${lat},${lng}`
  return `https://www.google.com/maps/dir/?api=1&destination=${lat},${lng}`
}

export function activeFilterCount(filters) {
  return filters.nenkategorite.length + filters.statuset.length + (filters.periudha ? 1 : 0) + (filters.inspektori ? 1 : 0) + (filters.fshati ? 1 : 0)
}

/** The active filters in words (the printed map). */
export function filterWords(t, filters, inspectors) {
  const words = []
  if (filters.nenkategorite.length) words.push(`${t('map.filters.subcategory')}: ${filters.nenkategorite.map((key) => subcategoryText(t, key)).join(', ')}`)
  if (filters.statuset.length) words.push(`${t('map.filters.status')}: ${filters.statuset.map((group) => t(`map.groups.${group}`)).join(', ')}`)
  if (filters.periudha === 'custom') {
    words.push(`${t('map.filters.period')}: ${[filters.nga, filters.deri].map((value) => value || '…').join(' – ')}`)
  } else if (filters.periudha) {
    words.push(`${t('map.filters.period')}: ${t(`map.periods.${filters.periudha}`)}`)
  }
  if (filters.inspektori) {
    const inspector = inspectors.find((p) => String(p.id) === String(filters.inspektori))
    words.push(`${t('map.filters.inspector')}: ${inspector?.emri ?? filters.inspektori}`)
  }
  if (filters.fshati) words.push(`${t('map.filters.village')}: ${filters.fshati}`)
  return words
}
