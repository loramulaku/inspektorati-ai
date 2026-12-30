import { Pencil, Trash2 } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import { Alert, Button, Card, EmptyState, Field, IconButton, Input, Select, useConfirm } from '../../components/ui'
import { subcategoryLabel } from '../../labels'
import { useToast } from '../../components/Toast'

/* "Titujt e pozitës" (admin): job titles, each linked to a category
   (the basis for per-category assignment later). */

const EMPTY = { emri: '', kategori_id: '', pershkrimi: '' }

export default function Titujt() {
  const { t } = useTranslation()
  const [ask, confirmDialog] = useConfirm()
  const [titles, setTitles] = useState([])
  const [sectors, setSectors] = useState([])
  const [form, setForm] = useState(EMPTY)
  const [editing, setEditing] = useState(null) // null = add, else the title being edited
  const [error, setError] = useState('')
  const toast = useToast()
  const [saving, setSaving] = useState(false)

  const load = useCallback(
    () =>
      Promise.all([api.get('/admin/tituj'), api.get('/admin/kategorite')])
        .then(([titlesResponse, sectorsResponse]) => {
          setTitles(titlesResponse.data)
          setSectors(sectorsResponse.data)
        })
        .catch((err) => setError(errorMessage(err))),
    [],
  )

  useEffect(() => {
    load()
  }, [load])

  const update = (field) => (event) => setForm((current) => ({ ...current, [field]: event.target.value }))
  const sectorName = (id) => subcategoryLabel(t, sectors.find((s) => s.id === id)?.emri) || '—'

  function edit(title) {
    setEditing(title)
    setForm({ emri: title.emri, kategori_id: title.kategori_id ?? '', pershkrimi: title.pershkrimi ?? '' })
  }

  async function save(event) {
    event.preventDefault()
    setError('')
    setSaving(true)
    const payload = {
      emri: form.emri.trim(),
      kategori_id: form.kategori_id ? Number(form.kategori_id) : null,
      pershkrimi: form.pershkrimi.trim() || null,
    }
    try {
      if (editing) await api.patch(`/admin/tituj/${editing.id}`, payload)
      else await api.post('/admin/tituj', payload)
      toast(editing ? t('adminTitles.saved') : t('adminTitles.created'))
      setEditing(null)
      setForm(EMPTY)
      await load()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  async function remove(title) {
    if (!(await ask({ title: t('adminTitles.confirmDelete', { name: title.emri }), confirmLabel: t('common.delete') }))) return
    setError('')
    try {
      await api.delete(`/admin/tituj/${title.id}`)
      toast(t('adminTitles.deleted'))
      await load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  return (
    <AppShell section="nav.titles" title={t('adminTitles.title')} subtitle={t('adminTitles.subtitle')}>
      {error && <Alert>{error}</Alert>}
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_380px] lg:items-start">
        <Card data-testid="titujt">
          {titles.length === 0 && <EmptyState title={t('adminTitles.empty')} hint={t('common.emptyAddHint')} />}
          <ul className="flex flex-col">
            {titles.map((title) => (
              <li key={title.id} className="flex items-center gap-3 border-b border-line py-3 last:border-b-0">
                <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <span className="text-body font-semibold text-ink">{title.emri}</span>
                  <span className="text-caption text-ink-2">
                    {sectorName(title.kategori_id)}
                    {title.pershkrimi ? ` · ${title.pershkrimi}` : ''}
                  </span>
                </span>
                <IconButton label={t('admin.edit')} onClick={() => edit(title)}>
                  <Pencil size={16} aria-hidden="true" />
                </IconButton>
                <IconButton label={t('admin.delete')} onClick={() => remove(title)} className="hover:!bg-danger-bg hover:!text-danger">
                  <Trash2 size={16} aria-hidden="true" />
                </IconButton>
              </li>
            ))}
          </ul>
        </Card>
        <Card>
          <h2 className="text-card-title font-bold text-ink">{editing ? t('adminTitles.edit') : t('adminTitles.add')}</h2>
          <form onSubmit={save} className="flex flex-col gap-3.5" noValidate>
            <Field label={t('adminTitles.name')} htmlFor="t-emri">
              <Input id="t-emri" value={form.emri} onChange={update('emri')} />
            </Field>
            <Field label={t('adminTitles.category')} htmlFor="t-kategoria">
              <Select id="t-kategoria" value={form.kategori_id} onChange={update('kategori_id')}>
                <option value="">{t('adminTitles.noCategory')}</option>
                {sectors.map((s) => (
                  <option key={s.id} value={s.id}>
                    {subcategoryLabel(t, s.emri)}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label={t('adminTitles.description')} optional htmlFor="t-pershkrimi">
              <Input id="t-pershkrimi" value={form.pershkrimi} onChange={update('pershkrimi')} />
            </Field>
            <div className="flex gap-2">
              <Button type="submit" disabled={saving || !form.emri.trim()}>
                {saving ? t('common.saving') : editing ? t('admin.saveChanges') : t('adminTitles.add')}
              </Button>
              {editing && (
                <Button variant="secondary" onClick={() => { setEditing(null); setForm(EMPTY) }}>
                  {t('common.cancel')}
                </Button>
              )}
            </div>
          </form>
        </Card>
      </div>
      {confirmDialog}
    </AppShell>
  )
}
