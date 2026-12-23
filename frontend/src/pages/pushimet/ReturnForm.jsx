import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import { Alert, Button, Field, Input } from '../../components/ui'
import { todayIso } from '../caktimi/helpers'

/* "Regjistro kthimin" (director): the actual return of an open leave. The backend decides on time /
   late (and the late note) and refuses a date before the start or after today; the date picker
   offers only that range (STEP 36). */

export default function ReturnForm({ leave, onSaved }) {
  const { t } = useTranslation()
  const [date, setDate] = useState(todayIso())
  const [note, setNote] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  async function save(event) {
    event.preventDefault()
    setError('')
    if (date < leave.data_fillimit) return setError(t('errors.return_before_start'))
    if (date > todayIso()) return setError(t('errors.return_in_future'))
    setSaving(true)
    try {
      const response = await api.patch(`/pushim/${leave.id}/kthim`, { data_reale_kthimit: date, verejtje: note.trim() || null })
      await onSaved(response.data)
    } catch (err) {
      setError(errorMessage(err))
      setSaving(false)
    }
  }

  return (
    <form onSubmit={save} className="flex flex-col gap-3" data-testid="kthimi" noValidate>
      {error && <Alert>{error}</Alert>}
      <Field label={t('leave.actualReturn')} htmlFor="kthimi-data" hint={t('calendar.returnHint')}>
        <Input id="kthimi-data" type="date" value={date} min={leave.data_fillimit} max={todayIso()} onChange={(e) => setDate(e.target.value)} />
      </Field>
      <Field label={t('leave.note')} optional htmlFor="kthimi-shenim">
        <Input id="kthimi-shenim" value={note} onChange={(e) => setNote(e.target.value)} />
      </Field>
      <Button type="submit" disabled={saving || !date} className="self-start">
        {saving ? t('common.saving') : t('leave.saveReturn')}
      </Button>
    </form>
  )
}
