/* Pure helpers of the "Lloji i parashtresës dhe afati" card (STEP 26), tested with Vitest. */

export const MIN_DAYS = 1
export const MAX_DAYS = 365

/** The starting choice: the AI's suggestion while the case is unconfirmed, else the current values. */
export function initialTypeChoice(data) {
  if (!data.aktuali.konfirmuar && data.sugjerimi) {
    return { lloji_id: String(data.sugjerimi.lloji.id), afati: String(data.sugjerimi.afati_dite) }
  }
  return {
    lloji_id: data.aktuali.lloji ? String(data.aktuali.lloji.id) : '',
    afati: data.aktuali.afati_dite ? String(data.aktuali.afati_dite) : '',
  }
}

/** Picking a type brings its own days (the officer may still edit them). */
export function typeChange(types, id) {
  const kind = types.find((t) => String(t.id) === String(id))
  return { lloji_id: String(id), afati: kind ? String(kind.afati_dite) : '' }
}

export function validDays(value) {
  const days = Number(value)
  return String(value).trim() !== '' && Number.isInteger(days) && days >= MIN_DAYS && days <= MAX_DAYS
}

/** The body of PUT /kerkesa/{id}/lloji, or null while the choice is incomplete. */
export function typeBody(choice) {
  if (!choice.lloji_id || !validDays(choice.afati)) return null
  return { lloji_parashtreses_id: Number(choice.lloji_id), afati_dite: Number(choice.afati) }
}

/** Nothing to confirm: already confirmed with exactly these values. */
export function sameAsConfirmed(data, choice) {
  const current = data.aktuali
  return Boolean(
    current.konfirmuar && current.lloji && String(current.lloji.id) === choice.lloji_id && String(current.afati_dite) === choice.afati,
  )
}

/** "Ligji 05/L-031 · Neni 127" (the article left out when the reference gives none). */
export function articleLabel(basis) {
  const law = basis.ligji_numri ? `Ligji ${basis.ligji_numri}` : basis.ligji_titulli
  return basis.neni ? `${law} · Neni ${basis.neni}` : law
}
