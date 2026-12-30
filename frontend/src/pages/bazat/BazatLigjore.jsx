import { FileText, Pencil, Trash2 } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import { useAuth } from '../../auth/useAuth'
import AppShell from '../../components/AppShell'
import { Alert, Button, Card, EmptyState, Field, IconButton, Input, Pill, Select, Textarea, useConfirm } from '../../components/ui'
import { subcategoryLabel } from '../../labels'
import { openFile } from '../../utils/download'
import { useToast } from '../../components/Toast'

/* "Baza ligjore e inspektimit" (director, admin): the legal bases an inspector
   picks in the procesverbal. Each is a title + an uploaded file. An entry used by
   a procesverbal is deactivated instead of deleted. */

const EMPTY = { titulli: '', pershkrimi: '', kategori_id: '' }

function BazaForm({ baza, categories, onSaved, onCancel }) {
  const { t } = useTranslation()
  const [form, setForm] = useState(
    baza ? { titulli: baza.titulli, pershkrimi: baza.pershkrimi ?? '', kategori_id: baza.kategori_id ?? '' } : EMPTY,
  )
  const [file, setFile] = useState(null)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const update = (field) => (event) => setForm((current) => ({ ...current, [field]: event.target.value }))

  async function submit(event) {
    event.preventDefault()
    setError('')
    if (form.titulli.trim().length < 2) {
      setError(t('errors.baza_title_invalid'))
      return
    }
    if (!baza && !file) {
      setError(t('errors.baza_file_required'))
      return
    }
    const data = new FormData()
    data.append('titulli', form.titulli.trim())
    data.append('pershkrimi', form.pershkrimi.trim())
    // 0 clears the category on an edit (an empty form field would be ignored)
    if (form.kategori_id || baza) data.append('kategori_id', form.kategori_id || '0')
    if (file) data.append('file', file)
    setSaving(true)
    try {
      if (baza) await api.patch(`/baza-ligjore/${baza.id}`, data)
      else await api.post('/baza-ligjore', data)
      onSaved(baza ? t('bases.saved') : t('bases.created'))
    } catch (err) {
      setError(errorMessage(err))
      setSaving(false)
    }
  }

  return (
    <Card data-testid="baza-form">
      <h2 className="text-card-title font-bold text-ink">{baza ? t('bases.editTitle') : t('bases.add')}</h2>
      {error && <Alert>{error}</Alert>}
      <form onSubmit={submit} className="flex flex-col gap-3.5" noValidate>
        <Field label={t('bases.titleLabel')} htmlFor="b-titulli" required>
          <Input id="b-titulli" value={form.titulli} onChange={update('titulli')} maxLength={255} />
        </Field>
        <Field label={t('bases.description')} optional htmlFor="b-pershkrimi">
          <Textarea id="b-pershkrimi" value={form.pershkrimi} onChange={update('pershkrimi')} className="!h-[80px]" />
        </Field>
        <Field label={t('bases.category')} optional htmlFor="b-kategoria">
          <Select id="b-kategoria" value={form.kategori_id} onChange={update('kategori_id')}>
            <option value="">{t('bases.noCategory')}</option>
            {categories.map((c) => (
              <option key={c.id} value={c.id}>
                {subcategoryLabel(t, c.emri)}
              </option>
            ))}
          </Select>
        </Field>
        <Field label={baza ? t('bases.replaceFile') : t('bases.file')} required={!baza} htmlFor="b-file" hint={t('bases.fileHint')}>
          <input
            id="b-file"
            type="file"
            accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
            onChange={(event) => setFile(event.target.files?.[0] ?? null)}
            className="text-meta text-ink-2 file:mr-3 file:rounded-sm file:border file:border-line file:bg-surface file:px-3 file:py-2 file:text-meta file:font-semibold"
          />
        </Field>
        <div className="flex gap-2">
          <Button type="submit" disabled={saving}>
            {saving ? t('common.saving') : baza ? t('bases.save') : t('bases.create')}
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

export default function BazatLigjore() {
  const { t } = useTranslation()
  const [ask, confirmDialog] = useConfirm()
  const { user } = useAuth()
  const [rows, setRows] = useState(null)
  const [categories, setCategories] = useState([])
  const [editing, setEditing] = useState(null)
  const [error, setError] = useState('')
  const toast = useToast()
  const [formKey, setFormKey] = useState(0)

  const load = useCallback(
    () =>
      api
        .get('/baza-ligjore', { params: { te_gjitha: true } })
        .then((response) => setRows(response.data))
        .catch((err) => setError(errorMessage(err))),
    [],
  )

  useEffect(() => {
    load()
    // the director reads the categorization list; the admin has its own (same categories)
    const request = user.role === 'admin' ? api.get('/admin/kategorite') : api.get('/kategorite')
    request
      .then(({ data }) =>
        setCategories(Array.isArray(data) ? data.flatMap((s) => [s, ...(s.nenkategorite ?? [])]) : [data.sektori, ...data.nenkategorite]),
      )
      .catch(() => setCategories([]))
  }, [load, user.role])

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

  const toggle = (baza) => {
    const data = new FormData()
    data.append('aktiv', String(!baza.aktiv))
    return act(() => api.patch(`/baza-ligjore/${baza.id}`, data), baza.aktiv ? t('bases.deactivated') : t('bases.activated'))
  }
  const remove = async (baza) => {
    if (!(await ask({ title: t('bases.confirmDelete', { title: baza.titulli }), confirmLabel: t('common.delete') }))) return
    act(() => api.delete(`/baza-ligjore/${baza.id}`), t('bases.deleted'))
  }

  function saved(message) {
    setEditing(null)
    setFormKey((k) => k + 1)
    toast(message)
    load()
  }

  return (
    <AppShell section="nav.legalBases" title={t('bases.title')} subtitle={t('bases.subtitle')}>
      {error && <Alert onClose={() => setError('')}>{error}</Alert>}
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_400px] lg:items-start">
        <Card data-testid="bazat">
          <h2 className="text-card-title font-bold text-ink">{t('bases.list')}</h2>
          {!rows && !error && <p className="text-meta text-ink-2">{t('common.loading')}</p>}
          {rows?.length === 0 && <EmptyState title={t('bases.empty')} hint={t('common.emptyAddHint')} />}
          <ul className="flex flex-col">
            {rows?.map((baza) => (
              <li key={baza.id} className="flex flex-col gap-2 border-b border-line py-3 last:border-b-0" data-id={baza.id}>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-body font-semibold text-ink">{baza.titulli}</span>
                  <Pill tone={baza.aktiv ? 'green' : 'neutral'}>{baza.aktiv ? t('bases.active') : t('bases.inactive')}</Pill>
                  {baza.kategoria && <Pill tone="teal">{subcategoryLabel(t, baza.kategoria)}</Pill>}
                </div>
                {baza.pershkrimi && <p className="text-meta text-ink-2">{baza.pershkrimi}</p>}
                <div className="flex flex-wrap items-center gap-2">
                  {baza.attachment_id && (
                    <Button size="sm" variant="soft" onClick={() => openFile(`/attachments/${baza.attachment_id}/download`).catch((err) => setError(errorMessage(err)))}>
                      <FileText size={14} aria-hidden="true" />
                      {t('bases.openFile')}
                    </Button>
                  )}
                  <IconButton label={t('bases.edit')} onClick={() => setEditing(baza)}>
                    <Pencil size={16} aria-hidden="true" />
                  </IconButton>
                  <Button size="sm" variant="secondary" onClick={() => toggle(baza)} data-testid="aktivizo">
                    {baza.aktiv ? t('bases.deactivate') : t('bases.activate')}
                  </Button>
                  {baza.ne_perdorim === 0 ? (
                    <IconButton label={t('bases.delete')} onClick={() => remove(baza)} className="hover:!bg-danger-bg hover:!text-danger">
                      <Trash2 size={16} aria-hidden="true" />
                    </IconButton>
                  ) : (
                    <span className="text-caption text-ink-2">{t('bases.used', { count: baza.ne_perdorim })}</span>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </Card>
        {editing ? (
          <BazaForm key={`edit-${editing.id}`} baza={editing} categories={categories} onSaved={saved} onCancel={() => setEditing(null)} />
        ) : (
          <BazaForm key={`new-${formKey}`} categories={categories} onSaved={saved} />
        )}
      </div>
      {confirmDialog}
    </AppShell>
  )
}
