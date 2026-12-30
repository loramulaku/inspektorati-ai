import { FileText, Pencil, Trash2 } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import { Alert, Button, Card, EmptyState, Field, IconButton, Input, Pill, Textarea, useConfirm } from '../../components/ui'
import { openFile } from '../../utils/download'
import { useToast } from '../../components/Toast'

/* "Llojet e inspektimit" (admin): the inspection types the procesverbal offers. Each has a
   title, a description (shown to the inspector as help) and, optionally, the source PDF it
   was taken from (the manual). A type in use is deactivated, never deleted. */

const EMPTY = { titulli: '', pershkrimi: '' }

function TypeForm({ kind, onSaved, onCancel }) {
  const { t } = useTranslation()
  const [form, setForm] = useState(kind ? { titulli: kind.titulli, pershkrimi: kind.pershkrimi ?? '' } : EMPTY)
  const [file, setFile] = useState(null)
  const [removeFile, setRemoveFile] = useState(false)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const update = (field) => (event) => setForm((current) => ({ ...current, [field]: event.target.value }))

  async function submit(event) {
    event.preventDefault()
    setError('')
    const titulli = form.titulli.trim()
    if (titulli.length < 2 || titulli.length > 160) return setError(t('errors.lloj_inspektimi_title_invalid'))
    const data = new FormData()
    data.append('titulli', titulli)
    data.append('pershkrimi', form.pershkrimi.trim())
    if (file) data.append('file', file)
    else if (kind && removeFile) data.append('hiq_skedarin', 'true')
    setSaving(true)
    try {
      if (kind) await api.patch(`/admin/llojet-inspektimit/${kind.id}`, data)
      else await api.post('/admin/llojet-inspektimit', data)
      onSaved(kind ? t('pvConfig.saved') : t('pvConfig.created'))
    } catch (err) {
      setError(errorMessage(err))
      setSaving(false)
    }
  }

  return (
    <Card data-testid="lloji-inspektimit-form">
      <h2 className="text-card-title font-bold text-ink">{kind ? t('pvConfig.editTitle') : t('pvConfig.add')}</h2>
      {error && <Alert>{error}</Alert>}
      <form onSubmit={submit} className="flex flex-col gap-3.5" noValidate>
        <Field label={t('inspectionTypes.titleLabel')} htmlFor="li-titulli" required>
          <Input id="li-titulli" value={form.titulli} onChange={update('titulli')} maxLength={160} />
        </Field>
        <Field label={t('inspectionTypes.description')} optional htmlFor="li-pershkrimi">
          <Textarea id="li-pershkrimi" value={form.pershkrimi} onChange={update('pershkrimi')} className="!h-[80px]" />
        </Field>
        <Field label={kind?.attachment_id ? t('inspectionTypes.replaceFile') : t('inspectionTypes.file')} optional htmlFor="li-file" hint={t('inspectionTypes.fileHint')}>
          <input
            id="li-file"
            type="file"
            accept=".pdf,application/pdf"
            onChange={(event) => setFile(event.target.files?.[0] ?? null)}
            className="text-meta text-ink-2 file:mr-3 file:rounded-sm file:border file:border-line file:bg-surface file:px-3 file:py-2 file:text-meta file:font-semibold"
          />
        </Field>
        {kind?.attachment_id && !file && (
          <label className="flex items-center gap-2 text-meta text-ink">
            <input id="li-hiq" type="checkbox" checked={removeFile} onChange={(event) => setRemoveFile(event.target.checked)} />
            {t('inspectionTypes.removeFile')}
          </label>
        )}
        <div className="flex gap-2">
          <Button type="submit" disabled={saving}>
            {saving ? t('common.saving') : kind ? t('pvConfig.save') : t('pvConfig.create')}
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

export default function LlojetInspektimit() {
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
        .get('/admin/llojet-inspektimit')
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

  const toggle = (kind) => {
    const data = new FormData()
    data.append('aktiv', String(!kind.aktiv))
    return act(() => api.patch(`/admin/llojet-inspektimit/${kind.id}`, data), kind.aktiv ? t('pvConfig.deactivated') : t('pvConfig.activated'))
  }
  const remove = async (kind) => {
    if (!(await ask({ title: t('pvConfig.confirmDelete', { name: kind.titulli }), confirmLabel: t('common.delete') }))) return
    act(() => api.delete(`/admin/llojet-inspektimit/${kind.id}`), t('pvConfig.deleted'))
  }

  function saved(message) {
    setEditing(null)
    setFormKey((k) => k + 1)
    toast(message)
    load()
  }

  return (
    <AppShell section="nav.inspectionTypes" title={t('inspectionTypes.title')} subtitle={t('inspectionTypes.subtitle')}>
      {error && <Alert onClose={() => setError('')}>{error}</Alert>}
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_400px] lg:items-start">
        <Card data-testid="llojet-inspektimit">
          <h2 className="text-card-title font-bold text-ink">{t('pvConfig.list')}</h2>
          {!rows && !error && <p className="text-meta text-ink-2">{t('common.loading')}</p>}
          {rows?.length === 0 && <EmptyState title={t('pvConfig.empty')} hint={t('common.emptyAddHint')} />}
          <ul className="flex flex-col">
            {rows?.map((kind) => (
              <li key={kind.id} className="flex flex-col gap-2 border-b border-line py-3 last:border-b-0" data-id={kind.id}>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-body font-semibold text-ink">{kind.titulli}</span>
                  <Pill tone={kind.aktiv ? 'green' : 'neutral'}>{kind.aktiv ? t('pvConfig.active') : t('pvConfig.inactive')}</Pill>
                </div>
                {kind.pershkrimi && <p className="text-meta text-ink-2">{kind.pershkrimi}</p>}
                <div className="flex flex-wrap items-center gap-2">
                  {kind.attachment_id && (
                    <Button
                      size="sm"
                      variant="soft"
                      onClick={() => openFile(`/attachments/${kind.attachment_id}/download`).catch((err) => setError(errorMessage(err)))}
                      data-testid="dokumenti"
                    >
                      <FileText size={14} aria-hidden="true" />
                      {t('inspectionTypes.openFile')}
                    </Button>
                  )}
                  <IconButton label={t('pvConfig.edit')} onClick={() => setEditing(kind)} data-testid="ndrysho">
                    <Pencil size={16} aria-hidden="true" />
                  </IconButton>
                  <Button size="sm" variant="secondary" onClick={() => toggle(kind)} data-testid="aktivizo">
                    {kind.aktiv ? t('pvConfig.deactivate') : t('pvConfig.activate')}
                  </Button>
                  {kind.ne_perdorim === 0 ? (
                    <IconButton label={t('pvConfig.delete')} onClick={() => remove(kind)} data-testid="fshi" className="hover:!bg-danger-bg hover:!text-danger">
                      <Trash2 size={16} aria-hidden="true" />
                    </IconButton>
                  ) : (
                    <span className="text-caption text-ink-2">{t('pvConfig.used', { count: kind.ne_perdorim })}</span>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </Card>
        {editing ? (
          <TypeForm key={`edit-${editing.id}`} kind={editing} onSaved={saved} onCancel={() => setEditing(null)} />
        ) : (
          <TypeForm key={`new-${formKey}`} onSaved={saved} />
        )}
      </div>
      {confirmDialog}
    </AppShell>
  )
}
