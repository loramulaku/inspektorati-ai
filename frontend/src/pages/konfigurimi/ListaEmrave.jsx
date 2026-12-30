import { Pencil, Trash2 } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import { Alert, Button, Card, EmptyState, Field, IconButton, Input, Pill, useConfirm } from '../../components/ui'
import { useToast } from '../../components/Toast'

/* An admin list behind a procesverbal dropdown where each entry is just a name: the reasons
   for deviating from the checklist (/admin/arsyet-devijimit) and the kinds of samples taken
   (/admin/llojet-mostrave). Add, rename, deactivate / activate; an entry in use is
   deactivated, never deleted. `list` = the i18n key of the page's title and subtitle. */

function NameForm({ endpoint, entry, onSaved, onCancel }) {
  const { t } = useTranslation()
  const [name, setName] = useState(entry?.emri ?? '')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  async function submit(event) {
    event.preventDefault()
    setError('')
    const emri = name.trim()
    if (emri.length < 2 || emri.length > 160) return setError(t('pvConfig.nameInvalid'))
    setSaving(true)
    try {
      if (entry) await api.patch(`${endpoint}/${entry.id}`, { emri })
      else await api.post(endpoint, { emri })
      onSaved(entry ? t('pvConfig.saved') : t('pvConfig.created'))
    } catch (err) {
      setError(errorMessage(err))
      setSaving(false)
    }
  }

  return (
    <Card data-testid="emri-form">
      <h2 className="text-card-title font-bold text-ink">{entry ? t('pvConfig.editTitle') : t('pvConfig.add')}</h2>
      {error && <Alert>{error}</Alert>}
      <form onSubmit={submit} className="flex flex-col gap-3.5" noValidate>
        <Field label={t('pvConfig.name')} htmlFor="k-emri" required>
          <Input id="k-emri" value={name} onChange={(event) => setName(event.target.value)} maxLength={160} />
        </Field>
        <div className="flex gap-2">
          <Button type="submit" disabled={saving}>
            {saving ? t('common.saving') : entry ? t('pvConfig.save') : t('pvConfig.create')}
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

export default function ListaEmrave({ endpoint, list }) {
  const { t } = useTranslation()
  const [ask, confirmDialog] = useConfirm()
  const [rows, setRows] = useState(null)
  const [editing, setEditing] = useState(null)
  const [formKey, setFormKey] = useState(0)
  const [error, setError] = useState('')
  const toast = useToast()

  const load = useCallback(
    () =>
      api
        .get(endpoint)
        .then((response) => setRows(response.data))
        .catch((err) => setError(errorMessage(err))),
    [endpoint],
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

  const toggle = (entry) =>
    act(() => api.patch(`${endpoint}/${entry.id}`, { aktiv: !entry.aktiv }), entry.aktiv ? t('pvConfig.deactivated') : t('pvConfig.activated'))
  const remove = async (entry) => {
    if (!(await ask({ title: t('pvConfig.confirmDelete', { name: entry.emri }), confirmLabel: t('common.delete') }))) return
    act(() => api.delete(`${endpoint}/${entry.id}`), t('pvConfig.deleted'))
  }

  function saved(message) {
    setEditing(null)
    setFormKey((k) => k + 1)
    toast(message)
    load()
  }

  return (
    <AppShell title={t(`${list}.title`)} subtitle={t(`${list}.subtitle`)}>
      {error && <Alert onClose={() => setError('')}>{error}</Alert>}
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_400px] lg:items-start">
        <Card data-testid="lista">
          <h2 className="text-card-title font-bold text-ink">{t('pvConfig.list')}</h2>
          {!rows && !error && <p className="text-meta text-ink-2">{t('common.loading')}</p>}
          {rows?.length === 0 && <EmptyState title={t('pvConfig.empty')} hint={t('common.emptyAddHint')} />}
          <ul className="flex flex-col">
            {rows?.map((entry) => (
              <li key={entry.id} className="flex flex-wrap items-center gap-2 border-b border-line py-3 last:border-b-0" data-id={entry.id}>
                <span className="text-body font-semibold text-ink">{entry.emri}</span>
                <Pill tone={entry.aktiv ? 'green' : 'neutral'}>{entry.aktiv ? t('pvConfig.active') : t('pvConfig.inactive')}</Pill>
                <div className="flex-1" />
                <IconButton label={t('pvConfig.edit')} onClick={() => setEditing(entry)} data-testid="ndrysho">
                  <Pencil size={16} aria-hidden="true" />
                </IconButton>
                <Button size="sm" variant="secondary" onClick={() => toggle(entry)} data-testid="aktivizo">
                  {entry.aktiv ? t('pvConfig.deactivate') : t('pvConfig.activate')}
                </Button>
                {entry.ne_perdorim === 0 ? (
                  <IconButton label={t('pvConfig.delete')} onClick={() => remove(entry)} data-testid="fshi" className="hover:!bg-danger-bg hover:!text-danger">
                    <Trash2 size={16} aria-hidden="true" />
                  </IconButton>
                ) : (
                  <span className="text-caption text-ink-2" data-testid="ne-perdorim">
                    {t('pvConfig.used', { count: entry.ne_perdorim })}
                  </span>
                )}
              </li>
            ))}
          </ul>
        </Card>
        {editing ? (
          <NameForm key={`edit-${editing.id}`} endpoint={endpoint} entry={editing} onSaved={saved} onCancel={() => setEditing(null)} />
        ) : (
          <NameForm key={`new-${formKey}`} endpoint={endpoint} onSaved={saved} />
        )}
      </div>
      {confirmDialog}
    </AppShell>
  )
}
