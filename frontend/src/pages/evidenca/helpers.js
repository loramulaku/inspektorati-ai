/* Helpers for "Evidenca e lëndëve", "Raporti statistikor" and the deadline alerts (STEP 22). */

export const RESULTS = ['ne_proces', 'miratuar', 'refuzuar', 'hedhur_poshte', 'pezulluar']
export const OPEN = 'ne_proces'
// the summary order of the officer's Excel
export const SUMMARY_RESULTS = ['miratuar', 'refuzuar', 'hedhur_poshte', 'pezulluar', 'ne_proces']
export const OTHER_BUCKET = 'te_tjera'

/** "dd.mm.yyyy" from an ISO date ("2026-10-06"), "—" when empty. */
export function shortDate(value) {
  if (!value) return '—'
  const [year, month, day] = String(value).slice(0, 10).split('-')
  return `${day}.${month}.${year}`
}

export function bucketLabel(t, afati) {
  return afati === OTHER_BUCKET ? t('register.otherBucket') : t('register.days', { count: afati })
}

export function yesNo(t, value) {
  if (value === null || value === undefined) return '—'
  return value ? t('register.yes') : t('register.no')
}

/** Pill tone of an open case's deadline: overdue red, near amber, otherwise none. */
export function deadlineTone(state) {
  return { kaluar: 'red', afer: 'amber' }[state] ?? null
}

/** Query params without the empty filters. */
export function filterParams(filters) {
  return Object.fromEntries(Object.entries(filters).filter(([, value]) => value !== '' && value !== null && value !== undefined))
}

/** The download name of an export, e.g. "evidenca_2026-10-01_2026-10-31.xlsx". */
export function exportName(base, { nga, deri } = {}, extension) {
  const period = nga || deri ? `_${nga || 'fillimi'}_${deri || 'sot'}` : ''
  return `${base}${period}.${extension}`
}

/** The edit form of a register row (strings, as the inputs hold them). */
export function formFromRow(row) {
  return {
    numri_protokollit: row.numri_protokollit ?? '',
    lloji_parashtreses_id: row.lloji_parashtreses ? String(row.lloji_parashtreses.id) : '',
    afati_dite: String(row.afati_dite ?? ''),
    data_fillimit: row.data_fillimit ?? '',
    rezultati: row.rezultati,
    data_perfundimit: row.data_perfundimit ?? '',
    numri_references_dokumentit: row.numri_references_dokumentit ?? '',
    zyrtari_vendosi_id: row.zyrtari ? String(row.zyrtari.id) : '',
    afat_shtyrje_data: '',
    afat_shtyrje_arsye: '',
  }
}

/** Only the fields that changed, in the API's types (PATCH /evidenca/{burimi}/{id}). */
export function patchFromForm(form, row) {
  const before = formFromRow(row)
  const patch = {}
  for (const field of ['numri_protokollit', 'data_fillimit', 'numri_references_dokumentit']) {
    if (form[field] !== before[field]) patch[field] = form[field].trim() === '' ? null : form[field].trim()
  }
  for (const field of ['lloji_parashtreses_id', 'afati_dite']) {
    if (form[field] !== before[field] && form[field] !== '') patch[field] = Number(form[field])
  }
  if (form.rezultati !== before.rezultati) patch.rezultati = form.rezultati
  if (form.rezultati !== OPEN) {
    if (form.data_perfundimit !== before.data_perfundimit) patch.data_perfundimit = form.data_perfundimit || null
    if (form.zyrtari_vendosi_id && form.zyrtari_vendosi_id !== before.zyrtari_vendosi_id) {
      patch.zyrtari_vendosi_id = Number(form.zyrtari_vendosi_id)
    }
  }
  if (form.afat_shtyrje_data) {
    patch.afat_shtyrje_data = form.afat_shtyrje_data
    patch.afat_shtyrje_arsye = form.afat_shtyrje_arsye.trim()
  }
  return patch
}

/** Can the one-time extension (LPPA Art. 99) still be recorded for this row? */
export function canExtend(row, today = new Date().toISOString().slice(0, 10)) {
  return row.rezultati === OPEN && !row.afat_shtyrje_data && today <= row.afati_fillestar
}

/** STEP 44: the full register's search box: every word must be in the row's numbers, applicant, description, type,
    officer or reference (case and Albanian letters ignored: "ç" = "c", "ë" = "e"). */
export function searchRows(rows, text) {
  const fold = (value) => String(value ?? '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '')
  const words = fold(text).split(/\s+/).filter(Boolean)
  if (words.length === 0) return rows
  return rows.filter((row) => {
    const officer = row.zyrtari ? `${row.zyrtari.emri} ${row.zyrtari.mbiemri}` : ''
    const haystack = fold([row.numri_protokollit, row.numri_gjurmimit, row.parashtruesi, row.pershkrimi, row.lloji_parashtreses?.emri, officer, row.numri_references_dokumentit].join(' '))
    return words.every((word) => haystack.includes(word))
  })
}
