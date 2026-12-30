import { Lock, Pencil, Trash2 } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import { Alert, Button, Card, Field, IconButton, Input, Pill, Select, useConfirm } from '../../components/ui'
import { subcategoryDescription, subcategoryLabel } from '../../labels'
import { useToast } from '../../components/Toast'

/* "Kategoritë" (admin): categories (sectors) and their subcategories.
   The 14 seeded rows the system and the AI rely on are protected: only their
   description may change. A row that is used cannot be deleted (409). */

const EMPTY = { emri: '', pershkrimi: '', parent_id: '' }

function Actions({ row, onEdit, onDelete }) {
  const { t } = useTranslation()
  return (
    <div className="flex shrink-0 gap-2">
      <IconButton label={t('admin.edit')} onClick={() => onEdit(row)}>
        <Pencil size={16} aria-hidden="true" />
      </IconButton>
      {!row.mbrojtur && (
        <IconButton label={t('admin.delete')} onClick={() => onDelete(row)} className="hover:!bg-danger-bg hover:!text-danger">
          <Trash2 size={16} aria-hidden="true" />
        </IconButton>
      )}
    </div>
  )
}

function Badges({ row }) {
  const { t } = useTranslation()
  return (
    <>
      {row.mbrojtur && (
        <span title={t('adminCategories.protectedHint')}>
          <Pill tone="neutral">
            <Lock size={11} className="mr-1" /> {t('adminCategories.protected')}
          </Pill>
        </span>
      )}
      {row.ne_perdorim > 0 && <Pill tone="teal">{t('adminCategories.inUse', { count: row.ne_perdorim })}</Pill>}
    </>
  )
}

export default function Kategorite() {
  const { t } = useTranslation()
  const [ask, confirmDialog] = useConfirm()
  const [sectors, setSectors] = useState([])
  const [form, setForm] = useState(EMPTY)
  // { kind: 'kategori' | 'nenkategori', row?: existing row being edited }
  const [target, setTarget] = useState({ kind: 'kategori' })
  const [error, setError] = useState('')
  const toast = useToast()
  const [saving, setSaving] = useState(false)

  const load = useCallback(
    () =>
      api
        .get('/admin/kategorite')
        .then((response) => setSectors(response.data))
        .catch((err) => setError(errorMessage(err))),
    [],
  )

  useEffect(() => {
    load()
  }, [load])

  const update = (field) => (event) => setForm((current) => ({ ...current, [field]: event.target.value }))
  const label = (row) => subcategoryLabel(t, row.emri)
  const description = (row) => subcategoryDescription(t, row.emri, row.pershkrimi)

  function startAdd(kind, parentId = '') {
    setTarget({ kind })
    setForm({ ...EMPTY, parent_id: parentId ? String(parentId) : sectors[0] ? String(sectors[0].id) : '' })
  }

  function startEdit(kind, row) {
    setTarget({ kind, row })
    setForm({ emri: row.emri, pershkrimi: row.pershkrimi ?? '', parent_id: row.parent_id ? String(row.parent_id) : '' })
  }

  async function save(event) {
    event.preventDefault()
    setError('')
    setSaving(true)
    const base = target.kind === 'kategori' ? '/admin/kategorite' : '/admin/nenkategorite'
    const payload = { pershkrimi: form.pershkrimi.trim() || null }
    // a protected row keeps its name (the server refuses a rename anyway)
    if (!target.row?.mbrojtur) payload.emri = form.emri.trim()
    if (target.kind === 'nenkategori' && !target.row?.mbrojtur) payload.parent_id = Number(form.parent_id)
    try {
      if (target.row) await api.patch(`${base}/${target.row.id}`, payload)
      else await api.post(base, payload)
      toast(target.row ? t('adminCategories.saved') : t('adminCategories.created'))
      startAdd(target.kind)
      await load()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  async function remove(kind, row) {
    if (!(await ask({ title: t('adminCategories.confirmDelete', { name: row.emri }), confirmLabel: t('common.delete') }))) return
    setError('')
    try {
      await api.delete(`${kind === 'kategori' ? '/admin/kategorite' : '/admin/nenkategorite'}/${row.id}`)
      toast(t('adminCategories.deleted'))
      await load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const editingProtected = Boolean(target.row?.mbrojtur)

  return (
    <AppShell section="nav.categories" title={t('adminCategories.title')} subtitle={t('adminCategories.subtitle')}>
      {error && <Alert>{error}</Alert>}
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_380px] lg:items-start">
        <div className="flex flex-col gap-5">
          {sectors.map((sector) => (
            <Card key={sector.id} data-testid="kategoria" data-id={sector.id}>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-card-title font-bold text-ink">{label(sector)}</h2>
                <Badges row={sector} />
                <div className="flex-1" />
                <Actions row={sector} onEdit={(r) => startEdit('kategori', r)} onDelete={(r) => remove('kategori', r)} />
              </div>
              {sector.pershkrimi && <p className="text-meta text-ink-2">{sector.pershkrimi}</p>}
              <ul className="flex flex-col">
                {sector.nenkategorite.length === 0 && <li className="text-meta text-ink-2">{t('adminCategories.empty')}</li>}
                {sector.nenkategorite.map((sub) => (
                  <li key={sub.id} className="flex flex-wrap items-center gap-2 border-t border-line py-2.5" data-id={sub.id}>
                    <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                      <span className="flex flex-wrap items-center gap-2 text-body font-semibold text-ink">
                        {label(sub)} <Badges row={sub} />
                      </span>
                      <span className="text-caption text-ink-2">{description(sub)}</span>
                    </span>
                    <Actions row={sub} onEdit={(r) => startEdit('nenkategori', r)} onDelete={(r) => remove('nenkategori', r)} />
                  </li>
                ))}
              </ul>
              <div>
                <Button size="sm" variant="soft" onClick={() => startAdd('nenkategori', sector.id)}>
                  + {t('adminCategories.addSubcategory')}
                </Button>
              </div>
            </Card>
          ))}
          <div>
            <Button variant="soft" onClick={() => startAdd('kategori')}>
              + {t('adminCategories.addCategory')}
            </Button>
          </div>
        </div>

        <Card data-testid="forma-kategorie">
          <h2 className="text-card-title font-bold text-ink">
            {target.row
              ? `${t('adminCategories.editTitle')}: ${label(target.row)}`
              : target.kind === 'kategori' ? t('adminCategories.addCategory') : t('adminCategories.addSubcategory')}
          </h2>
          {editingProtected && <Alert tone="amber">{t('adminCategories.protectedHint')}</Alert>}
          <form onSubmit={save} className="flex flex-col gap-3.5" noValidate>
            <Field label={t('adminCategories.name')} htmlFor="k-emri">
              <Input id="k-emri" value={form.emri} onChange={update('emri')} disabled={editingProtected} />
            </Field>
            {target.kind === 'nenkategori' && (
              <Field label={t('adminCategories.parent')} htmlFor="k-prindi">
                <Select id="k-prindi" value={form.parent_id} onChange={update('parent_id')} disabled={editingProtected}>
                  {sectors.map((s) => (
                    <option key={s.id} value={s.id}>
                      {label(s)}
                    </option>
                  ))}
                </Select>
              </Field>
            )}
            <Field label={t('adminCategories.description')} optional htmlFor="k-pershkrimi">
              <Input id="k-pershkrimi" value={form.pershkrimi} onChange={update('pershkrimi')} />
            </Field>
            <div className="flex gap-2">
              <Button type="submit" disabled={saving || !form.emri.trim()}>
                {saving
                  ? t('common.saving')
                  : target.row
                    ? t('admin.saveChanges')
                    : target.kind === 'kategori' ? t('adminCategories.addCategory') : t('adminCategories.addSubcategory')}
              </Button>
              {target.row && (
                <Button variant="secondary" onClick={() => startAdd(target.kind)}>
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
