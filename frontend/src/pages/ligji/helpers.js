/* Pure helpers for the "Baza ligjore (RAG)" screen (tested with Vitest). */

import { errorMessage } from '../../api/client'
import i18n from '../../i18n'
import { dateTime } from '../../utils/date'
import { fullName } from '../caktimi/helpers'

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

/** "konfirmuar nga Arta Krasniqi, 16.12.2026 10:20" (shown on hover of a "✓ Konfirmuar" badge). */
export function confirmedBy(t, article) {
  return t('articles.confirmedBy', {
    name: article.konfirmuar_nga ? fullName(article.konfirmuar_nga) : '—',
    date: dateTime(article.konfirmuar_at),
  })
}

/** The case's confirmation of this article (its catalog number), or null. */
export function confirmationOf(complaint, nr) {
  return complaint?.konfirmuara.find((n) => n.nr_katalogut === nr) ?? null
}

/** Why this user cannot confirm articles on the case (a translation key), or null when they can. */
export function readOnlyReason(complaint) {
  if (complaint.mund_te_konfirmoje) return null
  if (complaint.bllokuar) return 'articles.locked'
  return ['anuluar', 'mbyllur'].includes(complaint.status) ? 'errors.nenet_case_closed' : 'articles.readOnly'
}

/** The article (nr) with the highest match score, or null without results. */
export function bestMatchNr(results) {
  return results.reduce((best, r) => (best === null || r.ngjashmeria > best.ngjashmeria ? r : best), null)?.nr ?? null
}

/** ?kerkesa=12 → 12; anything else → null. */
export function complaintIdFromSearch(search) {
  const value = new URLSearchParams(search).get('kerkesa')
  return value && /^\d+$/.test(value) ? Number(value) : null
}
