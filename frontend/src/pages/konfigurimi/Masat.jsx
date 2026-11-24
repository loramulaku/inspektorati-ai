import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import { Alert, Button, Card, Field, Input, Pill } from '../../components/ui'

/* "Masat" (admin): the 4 measures of the escalation steps. The admin edits their name and
   description and decides whether the procesverbal asks for a date with the measure (e.g.
   "Afati për përmirësim", "Data e riinspektimit"). No measure is added or deleted: the
   escalation steps stay. */

function MeasureForm({ measure, onSaved, onCancel }) {
  const { t } = useTranslation()
  const [form, setForm] = useState({
    emri: measure.emri,
    pershkrimi: measure.pershkrimi ?? '',
    kerkon_date: measure.kerkon_date,
    emri_dates: measure.emri_dates ?? '',
  })
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const update = (field) => (event) => setForm((current) => ({ ...current, [field]: event.target.value }))

  async function submit(event) {
    event.preventDefault()
    setError('')
    if (form.emri.trim().length < 2) return setError(t('pvConfig.nameInvalid'))
    if (form.kerkon_date && !form.emri_dates.trim()) return setError(t('errors.masa_date_label_required'))
    setSaving(true)
    try {
      await api.patch(`/admin/masat/${measure.id}`, {
        emri: form.emri.trim(),
        pershkrimi: form.pershkrimi.trim() || null,
        kerkon_date: form.kerkon_date,
        emri_dates: form.emri_dates.trim() || null,
      })
      onSaved(t('pvConfig.saved'))
    } catch (err) {
      setError(errorMessage(err))
      setSaving(false)
    }
  }

  return (
    <Card data-testid="masa-form">
      <h2 className="text-card-title font-bold text-ink">{t('measures.editTitle', { step: measure.rendi })}</h2>
      {error && <Alert>{error}</Alert>}
      <form onSubmit={submit} className="flex flex-col gap-3.5" noValidate>
        <Field label={t('pvConfig.name')} htmlFor="m-emri" required>
          <Input id="m-emri" value={form.emri} onChange={update('emri')} maxLength={80} />
        </Field>
        <Field label={t('measures.description')} optional htmlFor="m-pershkrimi">
          <Input id="m-pershkrimi" value={form.pershkrimi} onChange={update('pershkrimi')} maxLength={255} />
        </Field>
        <label className="flex items-center gap-2 text-meta font-semibold text-ink">
          <input
            id="m-kerkon-date"
            type="checkbox"
            checked={form.kerkon_date}
            onChange={(event) => setForm((current) => ({ ...current, kerkon_date: event.target.checked }))}
          />
          {t('measures.requiresDate')}
        </label>
        {form.kerkon_date && (
          <Field label={t('measures.dateLabel')} htmlFor="m-emri-dates" required hint={t('measures.dateLabelHint')}>
            <Input id="m-emri-dates" value={form.emri_dates} onChange={update('emri_dates')} maxLength={80} />
          </Field>
        )}
        <div className="flex gap-2">
          <Button type="submit" disabled={saving}>
            {saving ? t('common.saving') : t('pvConfig.save')}
          </Button>
          <Button variant="secondary" onClick={onCancel}>
            {t('common.cancel')}
          </Button>
        </div>
      </form>
    </Card>
  )
}

export default function Masat() {
  const { t } = useTranslation()
  const [rows, setRows] = useState(null)
  const [editing, setEditing] = useState(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const load = useCallback(
    () =>
      api
        .get('/admin/masat')
        .then((response) => setRows(response.data))
        .catch((err) => setError(errorMessage(err))),
    [],
  )

  useEffect(() => {
    load()
  }, [load])

  function saved(message) {
    setEditing(null)
    setNotice(message)
    load()
  }

  return (
    <AppShell title={t('measures.title')} subtitle={t('measures.subtitle')}>
      {notice && <Alert tone="green" onClose={() => setNotice('')}>{notice}</Alert>}
      {error && <Alert onClose={() => setError('')}>{error}</Alert>}
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_400px] lg:items-start">
        <Card data-testid="masat">
          <h2 className="text-card-title font-bold text-ink">{t('pvConfig.list')}</h2>
          {!rows && !error && <p className="text-meta text-ink-2">{t('common.loading')}</p>}
          <ul className="flex flex-col">
            {rows?.map((measure) => (
              <li key={measure.id} className="flex flex-col gap-2 border-b border-line py-3 last:border-b-0" data-id={measure.id}>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-body font-semibold text-ink">
                    {measure.rendi}. {measure.emri}
                  </span>
                  {measure.kerkon_date ? (
                    <Pill tone="teal">{t('measures.withDate', { label: measure.emri_dates })}</Pill>
                  ) : (
                    <Pill tone="neutral">{t('measures.noDate')}</Pill>
                  )}
                  <div className="flex-1" />
                  <Button size="sm" variant="secondary" onClick={() => setEditing(measure)} data-testid="ndrysho">
                    {t('pvConfig.edit')}
                  </Button>
                </div>
                {measure.pershkrimi && <p className="text-meta text-ink-2">{measure.pershkrimi}</p>}
              </li>
            ))}
          </ul>
        </Card>
        {editing && <MeasureForm key={editing.id} measure={editing} onSaved={saved} onCancel={() => setEditing(null)} />}
      </div>
    </AppShell>
  )
}
