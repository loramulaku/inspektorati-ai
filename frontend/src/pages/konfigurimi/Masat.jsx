import { Pencil, Plus, Trash2 } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import { Alert, Button, Card, Field, IconButton, Input, Pill, useConfirm } from '../../components/ui'
import { useToast } from '../../components/Toast'

/* "Masat" (admin). STEP 44: full CRUD — the admin adds a measure (after the 4 escalation steps), edits its name,
   description and whether the procesverbal asks for a date with it (e.g. "Afati për përmirësim"), deactivates it
   (no longer offered in a new procesverbal) and deletes an added one no procesverbal uses. The 4 escalation steps
   ("Kompetenca & shkallëzimi" relies on them) are edited only. Every change is in the audit log. */

function MeasureForm({ measure, onSaved, onCancel }) {
  const { t } = useTranslation()
  const [form, setForm] = useState({
    emri: measure?.emri ?? '',
    pershkrimi: measure?.pershkrimi ?? '',
    kerkon_date: measure?.kerkon_date ?? false,
    emri_dates: measure?.emri_dates ?? '',
  })
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const update = (field) => (event) => setForm((current) => ({ ...current, [field]: event.target.value }))

  async function submit(event) {
    event.preventDefault()
    setError('')
    if (form.emri.trim().length < 2) return setError(t('measures.nameInvalid'))
    if (form.kerkon_date && !form.emri_dates.trim()) return setError(t('errors.masa_date_label_required'))
    setSaving(true)
    const body = {
      emri: form.emri.trim(),
      pershkrimi: form.pershkrimi.trim() || null,
      kerkon_date: form.kerkon_date,
      emri_dates: form.emri_dates.trim() || null,
    }
    try {
      if (measure) await api.patch(`/admin/masat/${measure.id}`, body)
      else await api.post('/admin/masat', body)
      onSaved(measure ? t('pvConfig.saved') : t('measures.added'))
    } catch (err) {
      setError(errorMessage(err))
      setSaving(false)
    }
  }

  return (
    <Card data-testid="masa-form">
      <h2 className="text-card-title font-bold text-ink">
        {measure ? t('measures.editTitle', { step: measure.rendi }) : t('measures.addTitle')}
      </h2>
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
          <Button type="submit" disabled={saving} data-testid="ruaj-masen">
            {saving ? t('common.saving') : measure ? t('pvConfig.save') : t('pvConfig.create')}
          </Button>
          {onCancel && (
            <Button variant="secondary" onClick={onCancel}>
              {t('common.cancel')}
            </Button>
          )}
        </div>
      </form>
    </Card>
  )
}

export default function Masat() {
  const { t } = useTranslation()
  const [ask, confirmDialog] = useConfirm()
  const [rows, setRows] = useState(null)
  const [editing, setEditing] = useState(null) // a measure, 'new', or null
  const [error, setError] = useState('')
  const toast = useToast()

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

  async function act(call, message) {
    setError('')
    try {
      await call()
      toast(message)
      await load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const toggle = (measure) =>
    act(() => api.patch(`/admin/masat/${measure.id}`, { aktiv: !measure.aktiv }), measure.aktiv ? t('pvConfig.deactivated') : t('pvConfig.activated'))
  const remove = async (measure) => {
    if (!(await ask({ title: t('pvConfig.confirmDelete', { name: measure.emri }), confirmLabel: t('common.delete') }))) return
    act(() => api.delete(`/admin/masat/${measure.id}`), t('pvConfig.deleted'))
  }

  function saved(message) {
    setEditing(null)
    toast(message)
    load()
  }

  return (
    <AppShell
      section="nav.measures"
      title={t('measures.title')}
      subtitle={t('measures.subtitle')}
      actions={
        <Button size="sm" onClick={() => setEditing('new')} data-testid="shto-mase">
          <Plus size={15} aria-hidden="true" />
          {t('measures.addTitle')}
        </Button>
      }
    >
      {error && <Alert onClose={() => setError('')}>{error}</Alert>}
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_400px] lg:items-start">
        <Card data-testid="masat">
          <h2 className="text-card-title font-bold text-ink">{t('pvConfig.list')}</h2>
          {!rows && !error && <p className="text-meta text-ink-2">{t('common.loading')}</p>}
          <ul className="flex flex-col">
            {rows?.map((measure) => (
              <li key={measure.id} className="flex flex-col gap-2 border-b border-line py-3 last:border-b-0" data-id={measure.id} data-aktiv={String(measure.aktiv)}>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-body font-semibold text-ink">
                    {measure.rendi}. {measure.emri}
                  </span>
                  {measure.kerkon_date ? (
                    <Pill tone="teal">{t('measures.withDate', { label: measure.emri_dates })}</Pill>
                  ) : (
                    <Pill tone="neutral">{t('measures.noDate')}</Pill>
                  )}
                  {measure.baze ? (
                    <Pill tone="neutral">{t('measures.base')}</Pill>
                  ) : (
                    <Pill tone={measure.aktiv ? 'green' : 'neutral'}>{measure.aktiv ? t('pvConfig.active') : t('pvConfig.inactive')}</Pill>
                  )}
                  <div className="flex-1" />
                  <IconButton label={t('pvConfig.edit')} onClick={() => setEditing(measure)} data-testid="ndrysho">
                    <Pencil size={16} aria-hidden="true" />
                  </IconButton>
                  {!measure.baze && (
                    <Button size="sm" variant="secondary" onClick={() => toggle(measure)} data-testid="aktivizo">
                      {measure.aktiv ? t('pvConfig.deactivate') : t('pvConfig.activate')}
                    </Button>
                  )}
                  {!measure.baze && !measure.ne_perdorim && (
                    <IconButton label={t('pvConfig.delete')} onClick={() => remove(measure)} className="hover:text-danger" data-testid="fshi">
                      <Trash2 size={16} aria-hidden="true" />
                    </IconButton>
                  )}
                </div>
                {measure.pershkrimi && <p className="text-meta text-ink-2">{measure.pershkrimi}</p>}
              </li>
            ))}
          </ul>
        </Card>
        {editing && (
          <MeasureForm
            key={editing === 'new' ? 'new' : editing.id}
            measure={editing === 'new' ? null : editing}
            onSaved={saved}
            onCancel={() => setEditing(null)}
          />
        )}
      </div>
      {confirmDialog}
    </AppShell>
  )
}
