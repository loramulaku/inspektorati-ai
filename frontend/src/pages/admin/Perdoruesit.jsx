import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import { ROLES } from '../../auth/roles'
import { useAuth } from '../../auth/useAuth'
import AppShell from '../../components/AppShell'
import { Pencil, Search, Trash2 } from 'lucide-react'
import { TABLE } from '../../components/table'
import { Alert, Button, Card, EmptyState, Field, IconButton, Input, Pill, Select, TableFrame, useConfirm } from '../../components/ui'
import { dateTime } from '../../utils/date'
import { useToast } from '../../components/Toast'
import { matchUsers, userFieldError } from './helpers'

/* "Përdoruesit & rolet" (admin): users of every role (incl. directors).
   An inspector needs a job title. Delete only works for a user with no history;
   otherwise the server says to deactivate instead. */

const ROLE_TONE = { inspektor: 'teal', drejtor: 'amber', admin: 'neutral' }
const EMPTY_FORM = { emri: '', mbiemri: '', email: '', role: 'inspektor', titull_id: '', telefoni: '', nr_karteles: '', password: '' }

function UserForm({ user, titles, onSaved, onCancel }) {
  const { t } = useTranslation()
  const [form, setForm] = useState(() =>
    user
      ? {
          emri: user.emri,
          mbiemri: user.mbiemri,
          email: user.email,
          role: user.role,
          titull_id: user.titull_id ?? '',
          telefoni: user.telefoni ?? '',
          nr_karteles: user.nr_karteles ?? '',
          password: '',
        }
      : { ...EMPTY_FORM, titull_id: titles.length === 1 ? String(titles[0].id) : '' },
  )
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [touched, setTouched] = useState({})

  const update = (field) => (event) => setForm((current) => ({ ...current, [field]: event.target.value }))
  const leave = (field) => () => setTouched((current) => ({ ...current, [field]: true }))
  const problem = (field) => (touched[field] ? userFieldError(field, form[field]) : '')
  const errorOf = (field) => (problem(field) ? t(problem(field)) : '')

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setSaving(true)
    const payload = {
      emri: form.emri.trim(),
      mbiemri: form.mbiemri.trim(),
      email: form.email.trim(),
      role: form.role,
      titull_id: form.titull_id ? Number(form.titull_id) : null,
      telefoni: form.telefoni.trim() || null,
      nr_karteles: form.nr_karteles.trim() || null,
    }
    try {
      if (user) {
        await api.patch(`/admin/perdorues/${user.id}`, payload)
      } else {
        await api.post('/admin/perdorues', { ...payload, password: form.password })
      }
      onSaved(user ? t('admin.saved') : t('admin.created', { name: `${payload.emri} ${payload.mbiemri}` }))
    } catch (err) {
      setError(errorMessage(err))
      setSaving(false)
    }
  }

  return (
    <Card data-testid="forma-perdoruesi">
      <h2 className="text-card-title font-bold text-ink">{user ? t('admin.editTitle') : t('admin.addTitle')}</h2>
      <form onSubmit={handleSubmit} className="flex flex-col gap-3.5" noValidate>
        {error && <Alert>{error}</Alert>}
        <div className="grid gap-3.5 md:grid-cols-3">
          <Field label={t('admin.name')} required htmlFor="u-emri" error={errorOf('emri')}>
            <Input id="u-emri" value={form.emri} onChange={update('emri')} onBlur={leave('emri')} invalid={Boolean(problem('emri'))} aria-invalid={Boolean(problem('emri'))} />
          </Field>
          <Field label={t('admin.surname')} required htmlFor="u-mbiemri" error={errorOf('mbiemri')}>
            <Input id="u-mbiemri" value={form.mbiemri} onChange={update('mbiemri')} onBlur={leave('mbiemri')} invalid={Boolean(problem('mbiemri'))} aria-invalid={Boolean(problem('mbiemri'))} />
          </Field>
          <Field label={t('common.email')} required htmlFor="u-email" error={errorOf('email')}>
            <Input id="u-email" type="email" value={form.email} onChange={update('email')} onBlur={leave('email')} invalid={Boolean(problem('email'))} aria-invalid={Boolean(problem('email'))} placeholder={t('login.emailPlaceholder')} />
          </Field>
          <Field label={t('admin.role')} htmlFor="u-role">
            <Select id="u-role" value={form.role} onChange={update('role')}>
              {ROLES.map((value) => (
                <option key={value} value={value}>
                  {t(`roles.${value}`)}
                </option>
              ))}
            </Select>
          </Field>
          <Field label={t('admin.jobTitle')} htmlFor="u-titulli" hint={form.role === 'inspektor' ? t('admin.titleHint') : ''}>
            <Select id="u-titulli" value={form.titull_id} onChange={update('titull_id')}>
              <option value="">{t('admin.noTitle')}</option>
              {titles.map((title) => (
                <option key={title.id} value={title.id}>
                  {title.emri}
                </option>
              ))}
            </Select>
          </Field>
          <Field label={t('admin.phone')} optional htmlFor="u-telefoni">
            <Input id="u-telefoni" value={form.telefoni} onChange={update('telefoni')} placeholder="044 123 456" />
          </Field>
          <Field label={t('cardNumber.label')} optional htmlFor="u-kartela" hint={t('cardNumber.hint')}>
            <Input id="u-kartela" value={form.nr_karteles} onChange={update('nr_karteles')} maxLength={40} autoComplete="off" />
          </Field>
          {!user && (
            <Field label={t('admin.initialPassword')} required htmlFor="u-password" hint={t('admin.passwordHint')} error={errorOf('password')}>
              <Input id="u-password" type="password" autoComplete="new-password" value={form.password} onChange={update('password')} onBlur={leave('password')} invalid={Boolean(problem('password'))} aria-invalid={Boolean(problem('password'))} />
            </Field>
          )}
        </div>
        <div className="flex gap-2.5 md:max-w-[480px]">
          <Button type="submit" className="flex-1" disabled={saving}>
            {saving ? t('common.saving') : user ? t('admin.saveChanges') : t('admin.create')}
          </Button>
          <Button variant="secondary" onClick={onCancel}>
            {t('common.cancel')}
          </Button>
        </div>
      </form>
    </Card>
  )
}

export default function Perdoruesit() {
  const { t } = useTranslation()
  const [ask, confirmDialog] = useConfirm()
  const { user: me } = useAuth()
  const [users, setUsers] = useState([])
  const [titles, setTitles] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const toast = useToast()
  // null = no form, 'new' = create form, a user object = edit form
  const [editing, setEditing] = useState(null)
  const [query, setQuery] = useState('')

  const load = useCallback(
    () =>
      api
        .get('/admin/perdorues')
        .then((response) => setUsers(response.data))
        .catch((err) => setError(errorMessage(err)))
        .finally(() => setLoading(false)),
    [],
  )

  useEffect(() => {
    load()
    api
      .get('/admin/tituj')
      .then((response) => setTitles(response.data))
      .catch(() => setTitles([]))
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

  async function toggleActive(user) {
    const name = `${user.emri} ${user.mbiemri}`
    if (user.aktiv) {
      if (!(await ask({ title: t('admin.confirmDeactivate', { name }), confirmLabel: t('admin.deactivate') }))) return
      return act(() => api.patch(`/admin/perdorues/${user.id}`, { aktiv: false }), t('admin.deactivated', { name }))
    }
    return act(() => api.patch(`/admin/perdorues/${user.id}`, { aktiv: true }), t('admin.activated', { name }))
  }

  async function remove(user) {
    const name = `${user.emri} ${user.mbiemri}`
    if (!(await ask({ title: t('admin.confirmDelete', { name }), confirmLabel: t('common.delete') }))) return
    return act(() => api.delete(`/admin/perdorues/${user.id}`), t('admin.deleted', { name }))
  }

  async function handleSaved(message) {
    setEditing(null)
    toast(message)
    await load()
  }

  const activeCount = users.filter((u) => u.aktiv).length
  const shown = matchUsers(users, query)

  return (
    <AppShell section="nav.users" title={t('admin.title')} subtitle={t('admin.subtitle', { count: users.length, active: activeCount })} fill="table">
      {error && <Alert>{error}</Alert>}
      <div className="flex flex-wrap items-center gap-2.5">
        <div className="relative w-full sm:w-[320px]">
          <Search size={15} className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-ink-2" aria-hidden="true" />
          <Input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={t('admin.search')}
            aria-label={t('admin.search')}
            className="py-2.5 pl-9"
            data-testid="kerko"
          />
        </div>
        <Button className="sm:ml-auto" onClick={() => setEditing('new')}>{t('admin.add')}</Button>
      </div>

      {editing && (
        <UserForm
          key={editing === 'new' ? 'new' : editing.id}
          user={editing === 'new' ? null : editing}
          titles={titles}
          onSaved={handleSaved}
          onCancel={() => setEditing(null)}
        />
      )}

      <TableFrame label={t('admin.title')} className={`table-card shrink-0 rounded-card border border-table-edge bg-surface ${TABLE.fitCard} ${TABLE.fitFrame}`}>
        <table className={TABLE.table} data-testid="perdoruesit">
          <thead className={TABLE.head}>
            <tr className={TABLE.headRow}>
              <th className={TABLE.th}>{t('admin.name')}</th>
              <th className={`${TABLE.th} w-[100px] text-center`}>{t('admin.role')}</th>
              <th className={`${TABLE.th} hidden xl:table-cell`}>{t('admin.jobTitle')}</th>
              <th className={`${TABLE.th} w-[100px] text-center`}>{t('admin.status')}</th>
              <th className={`${TABLE.th} text-right`}>{t('admin.actions')}</th>
            </tr>
          </thead>
          <tbody>
            {loading && (
              <tr>
                <td colSpan={5} data-keep className="px-5 py-12 text-center text-meta text-ink-2">{t('common.loading')}</td>
              </tr>
            )}
            {!loading && shown.length === 0 && (
              <tr>
                <td colSpan={5}>
                  <EmptyState title={t('common.noMatches')} hint={t('common.noMatchesHint')} />
                </td>
              </tr>
            )}
            {shown.map((u) => (
              <tr key={u.id} data-email={u.email}>
                <td className={TABLE.td}>
                  <div className="text-body font-semibold text-ink">
                    {u.emri} {u.mbiemri}
                    {u.id === me.id && <span className="font-normal text-ink-2"> {t('common.you')}</span>}
                  </div>
                  <div className="text-meta break-all text-ink-2" data-testid="email">{u.email}</div>
                  {u.titulli && <div className="text-caption text-ink-2 xl:hidden">{u.titulli}</div>}
                  <div className="text-caption text-ink-2">{t('admin.createdAt', { date: dateTime(u.created_at) })}</div>
                </td>
                <td className={`${TABLE.td} text-center`}>
                  <Pill tone={ROLE_TONE[u.role]}>{t(`roles.${u.role}`)}</Pill>
                </td>
                <td className={`${TABLE.td} hidden text-meta text-ink-2 xl:table-cell`}>{u.titulli ?? '—'}</td>
                <td className={`${TABLE.td} text-center`}>
                  <Pill tone={u.aktiv ? 'green' : 'neutral'}>{u.aktiv ? t('admin.active') : t('admin.inactive')}</Pill>
                </td>
                <td className={TABLE.td}>
                  <div className="flex items-center justify-end gap-1.5">
                    <IconButton label={t('admin.edit')} onClick={() => setEditing(u)}>
                      <Pencil size={16} aria-hidden="true" />
                    </IconButton>
                    {u.id !== me.id && (
                      <>
                        <Button size="sm" variant={u.aktiv ? 'destructive' : 'soft'} onClick={() => toggleActive(u)}>
                          {u.aktiv ? t('admin.deactivate') : t('admin.activate')}
                        </Button>
                        <IconButton label={t('admin.delete')} onClick={() => remove(u)} className="hover:!bg-danger-bg hover:!text-danger">
                          <Trash2 size={16} aria-hidden="true" />
                        </IconButton>
                      </>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableFrame>
      {confirmDialog}
    </AppShell>
  )
}
