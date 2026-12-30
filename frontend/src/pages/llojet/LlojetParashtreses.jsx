import { Pencil, Trash2 } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import { useAuth } from '../../auth/useAuth'
import AppShell from '../../components/AppShell'
import { Alert, Button, Card, EmptyState, Field, IconButton, Input, Pill, Select, Textarea, useConfirm } from '../../components/ui'
import { useToast } from '../../components/Toast'

/* "Llojet e parashtresës": each kind of case and its legal deadline in days — the single
   source of "how many days does this case have" (LPPA Art. 98: 45 days unless a special law
   sets another; Art. 127: an appeal within 30 days). The admin manages them; the director
   reads them. A type in use is deactivated, never deleted. */

const EMPTY = { emri: '', afati_dite: '', baza_ligjore: '', pershkrimi: '', parazgjedhur_per: '' }

function TypeForm({ type, onSaved, onCancel }) {
  const { t } = useTranslation()
  const [form, setForm] = useState(
    type
      ? {
          emri: type.emri,
          afati_dite: String(type.afati_dite),
          baza_ligjore: type.baza_ligjore ?? '',
          pershkrimi: type.pershkrimi ?? '',
          parazgjedhur_per: type.parazgjedhur_per ?? '',
        }
      : EMPTY,
  )
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const set = (field) => (event) => setForm((current) => ({ ...current, [field]: event.target.value }))

  async function submit(event) {
    event.preventDefault()
    setError('')
    const days = Number(form.afati_dite)
    if (form.emri.trim().length < 2 || form.emri.trim().length > 120) return setError(t('deadlineTypes.nameInvalid'))
    if (!Number.isInteger(days) || days < 1 || days > 365) return setError(t('deadlineTypes.daysInvalid'))
    const body = {
      emri: form.emri.trim(),
      afati_dite: days,
      baza_ligjore: form.baza_ligjore.trim() || null,
      pershkrimi: form.pershkrimi.trim() || null,
    }
    // the default is only sent when chosen (it moves from the other type); it cannot be removed here
    if (form.parazgjedhur_per && form.parazgjedhur_per !== (type?.parazgjedhur_per ?? '')) body.parazgjedhur_per = form.parazgjedhur_per
    setSaving(true)
    try {
      if (type) await api.patch(`/llojet-parashtreses/${type.id}`, body)
      else await api.post('/llojet-parashtreses', body)
      onSaved(type ? t('deadlineTypes.saved') : t('deadlineTypes.created'))
    } catch (err) {
      setError(errorMessage(err))
      setSaving(false)
    }
  }

  return (
    <Card data-testid="lloji-form">
      <h2 className="text-card-title font-bold text-ink">{type ? t('deadlineTypes.editTitle') : t('deadlineTypes.add')}</h2>
      {error && <Alert>{error}</Alert>}
      <form onSubmit={submit} className="flex flex-col gap-3.5" noValidate>
        <Field label={t('deadlineTypes.name')} htmlFor="l-emri" required>
          <Input id="l-emri" value={form.emri} onChange={set('emri')} maxLength={120} />
        </Field>
        <Field label={t('deadlineTypes.days')} htmlFor="l-afati" required>
          <Input id="l-afati" type="number" min={1} max={365} value={form.afati_dite} onChange={set('afati_dite')} />
        </Field>
        <Field label={t('deadlineTypes.legalBasis')} htmlFor="l-baza" optional>
          <Textarea id="l-baza" value={form.baza_ligjore} onChange={set('baza_ligjore')} className="!h-[80px]" />
        </Field>
        <Field label={t('deadlineTypes.description')} htmlFor="l-pershkrimi" optional hint={t('deadlineTypes.descriptionHint')}>
          <Textarea id="l-pershkrimi" value={form.pershkrimi} onChange={set('pershkrimi')} maxLength={2000} className="!h-[80px]" />
        </Field>
        <Field label={t('deadlineTypes.defaultFor')} htmlFor="l-default" optional>
          <Select id="l-default" value={form.parazgjedhur_per} onChange={set('parazgjedhur_per')} disabled={Boolean(type?.parazgjedhur_per)}>
            <option value="">{t('deadlineTypes.noDefault')}</option>
            <option value="kerkese">{t('deadlineTypes.defaultKerkese')}</option>
            <option value="ankese">{t('deadlineTypes.defaultAnkese')}</option>
          </Select>
        </Field>
        <div className="flex gap-2">
          <Button type="submit" disabled={saving}>
            {saving ? t('common.saving') : type ? t('deadlineTypes.save') : t('deadlineTypes.create')}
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

export default function LlojetParashtreses() {
  const { t } = useTranslation()
  const [ask, confirmDialog] = useConfirm()
  const { user } = useAuth()
  const canManage = user.role === 'admin'
  const [rows, setRows] = useState(null)
  const [editing, setEditing] = useState(null)
  const [formKey, setFormKey] = useState(0)
  const [error, setError] = useState('')
  const toast = useToast()

  const load = useCallback(
    () =>
      api
        .get('/llojet-parashtreses', { params: { te_gjitha: true } })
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

  const toggle = (type) =>
    act(() => api.patch(`/llojet-parashtreses/${type.id}`, { aktiv: !type.aktiv }), type.aktiv ? t('deadlineTypes.deactivated') : t('deadlineTypes.activated'))
  const remove = async (type) => {
    if (!(await ask({ title: t('deadlineTypes.confirmDelete', { name: type.emri }), confirmLabel: t('common.delete') }))) return
    act(() => api.delete(`/llojet-parashtreses/${type.id}`), t('deadlineTypes.deleted'))
  }

  function saved(message) {
    setEditing(null)
    setFormKey((k) => k + 1)
    toast(message)
    load()
  }

  return (
    <AppShell section="nav.deadlineTypes" title={t('deadlineTypes.title')} subtitle={t('deadlineTypes.subtitle')}>
      {error && <Alert onClose={() => setError('')}>{error}</Alert>}
      {!canManage && <Alert tone="teal">{t('deadlineTypes.readOnly')}</Alert>}
      <div className={canManage ? 'grid gap-5 lg:grid-cols-[minmax(0,1fr)_400px] lg:items-start' : ''}>
        <Card data-testid="llojet">
          <h2 className="text-card-title font-bold text-ink">{t('deadlineTypes.list')}</h2>
          {!rows && !error && <p className="text-meta text-ink-2">{t('common.loading')}</p>}
          {rows?.length === 0 && <EmptyState title={t('deadlineTypes.empty')} hint={t('common.emptyAddHint')} />}
          <ul className="flex flex-col">
            {rows?.map((type) => (
              <li key={type.id} className="flex flex-col gap-2 border-b border-line py-3 last:border-b-0" data-id={type.id}>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-body font-semibold text-ink">{type.emri}</span>
                  <Pill tone="teal">{t('register.days', { count: type.afati_dite })}</Pill>
                  {type.parazgjedhur_per && <Pill tone="green">{t(`deadlineTypes.isDefault.${type.parazgjedhur_per}`)}</Pill>}
                  {!type.aktiv && <Pill tone="neutral">{t('deadlineTypes.inactive')}</Pill>}
                </div>
                {type.baza_ligjore && <p className="text-meta text-ink-2">{type.baza_ligjore}</p>}
                {canManage && (
                  <div className="flex flex-wrap items-center gap-2">
                    <IconButton label={t('deadlineTypes.edit')} onClick={() => setEditing(type)}>
                      <Pencil size={16} aria-hidden="true" />
                    </IconButton>
                    {!type.parazgjedhur_per && (
                      <Button size="sm" variant="secondary" onClick={() => toggle(type)} data-testid="aktivizo">
                        {type.aktiv ? t('deadlineTypes.deactivate') : t('deadlineTypes.activate')}
                      </Button>
                    )}
                    {type.ne_perdorim === 0 && !type.parazgjedhur_per ? (
                      <IconButton label={t('deadlineTypes.delete')} onClick={() => remove(type)} className="hover:!bg-danger-bg hover:!text-danger">
                        <Trash2 size={16} aria-hidden="true" />
                      </IconButton>
                    ) : (
                      type.ne_perdorim > 0 && <span className="text-caption text-ink-2">{t('deadlineTypes.used', { count: type.ne_perdorim })}</span>
                    )}
                  </div>
                )}
              </li>
            ))}
          </ul>
        </Card>
        {canManage &&
          (editing ? (
            <TypeForm key={`edit-${editing.id}`} type={editing} onSaved={saved} onCancel={() => setEditing(null)} />
          ) : (
            <TypeForm key={`new-${formKey}`} onSaved={saved} />
          ))}
      </div>
      {confirmDialog}
    </AppShell>
  )
}
