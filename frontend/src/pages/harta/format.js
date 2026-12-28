import { dateTime } from '../../utils/date'

/* Small text helpers of the map page (STEP 32). */

/** "20.12.2026": the day of a case, without the time. */
export function day(value) {
  return value ? dateTime(value).split(' ')[0] : '—'
}

export function subcategoryText(t, key) {
  return t(`subcategories.${key}`)
}

/** "Hap në Google Maps" (STEP 37): the route by car from the municipality building (origin) to the
    case (destination, exact or approximate). Google Maps opens it in its app on a phone, too.
    Only opened on a click: nothing is sent anywhere before that. */
export function directionsUrl(origin, destination) {
  const at = (point) => `${point.lat},${point.lng}`
  return `https://www.google.com/maps/dir/?api=1&origin=${at(origin)}&destination=${at(destination)}&travelmode=driving`
}

/* STEP 33: where a case's point came from (lokacionet.burimi) and how exact it is. */
export const LOCATION_SOURCES = ['qytetari', 'ai', 'mesuar', 'drejtori', 'inspektori', 'tekst']

/** "gjetur nga AI · E saktë": the source of the point and its precision, in words. */
export function locationSource(t, { burimi, perafert }) {
  const source = LOCATION_SOURCES.includes(burimi) ? t(`map.source.${burimi}`) : t('map.source.unknown')
  return `${source} · ${t(perafert ? 'map.source.approximate' : 'map.source.exact')}`
}

/** May this user correct the point of a map case: the director, or the case's primary inspector
    (the server checks it again). */
export function canCorrect(user, item) {
  return user?.role === 'drejtor' || (user?.role === 'inspektor' && item?.inspektori_id === user.id)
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
  if (filters.q) words.push(`${t('map.search.label')}: «${filters.q}»`)
  return words
}
