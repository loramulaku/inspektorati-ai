/* Pure helpers for the "Baza ligjore (RAG)" screen (tested with Vitest). */

import { errorMessage } from '../../api/client'
import i18n from '../../i18n'

/* A search takes well under a second; only in the first seconds after the backend starts (the
   model is still loading) can it take longer. Past this the screen says so instead of spinning. */
export const SEARCH_TIMEOUT_MS = 20000

/** The message of a failed legal search; a timeout says what to do, not "the server is off". */
export function searchError(error) {
  return error.code === 'ETIMEDOUT' ? i18n.t('legal.timeout') : errorMessage(error)
}

// Which text the complaint search used (GET /kerkesa/{id}/nenet → burimi_i_pyetjes) → translation key.
export const QUERY_SOURCE = {
  permbledhja_ai: 'legal.querySource.permbledhja_ai',
  teksti_qytetarit: 'legal.querySource.teksti_qytetarit',
}

/** 0.873 → "87%"; no value → "—". */
export function formatMatch(similarity) {
  if (similarity === null || similarity === undefined) return '—'
  return `${Math.round(similarity * 100)}%`
}

/** Penalty article + fine as shown (labels in the chosen language; the values are
    catalog data); an uncertain one is never shown as final. */
export function penaltyLines(result) {
  const mark = result.denimi_i_pasigurt ? ` ${i18n.t('legal.uncertainMark')}` : ''
  return [
    { label: i18n.t('legal.penaltyArticle'), value: (result.neni_ndeshkues || '—') + mark },
    { label: i18n.t('legal.fine'), value: (result.gjoba || '—') + mark },
  ]
}

/** The selected result first in the main card; the rest go to "Nene të tjera të ngjashme". */
export function splitResults(results, selectedNr) {
  const main = results.find((r) => r.nr === selectedNr) ?? results[0] ?? null
  return { main, others: results.filter((r) => r !== main) }
}

/** ?kerkesa=12 → 12; anything else → null. */
export function complaintIdFromSearch(search) {
  const value = new URLSearchParams(search).get('kerkesa')
  return value && /^\d+$/.test(value) ? Number(value) : null
}
