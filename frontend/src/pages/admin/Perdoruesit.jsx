import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import { ROLES } from '../../auth/roles'
import { useAuth } from '../../auth/useAuth'
import AppShell from '../../components/AppShell'
import { Alert, Button, Card, Field, Input, Pill, Select } from '../../components/ui'
import { dateTime } from '../../utils/date'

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

  const update = (field) => (event) => setForm((current) => ({ ...current, [field]: event.target.value }))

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
          <Field label={t('admin.name')} htmlFor="u-emri">
            <Input id="u-emri" value={form.emri} onChange={update('emri')} />
          </Field>
          <Field label={t('admin.surname')} htmlFor="u-mbiemri">
            <Input id="u-mbiemri" value={form.mbiemri} onChange={update('mbiemri')} />
          </Field>
          <Field label={t('common.email')} htmlFor="u-email">
            <Input id="u-email" type="email" value={form.email} onChange={update('email')} placeholder={t('login.emailPlaceholder')} />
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
            <Field label={t('admin.initialPassword')} htmlFor="u-password" hint={t('admin.passwordHint')}>
              <Input id="u-password" type="password" autoComplete="new-password" value={form.password} onChange={update('password')} />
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
  const { user: me } = useAuth()
  const [users, setUsers] = useState([])
  const [titles, setTitles] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  // null = no form, 'new' = create form, a user object = edit form
  const [editing, setEditing] = useState(null)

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
    setNotice('')
    try {
      await call()
      setNotice(message)
      await load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  function toggleActive(user) {
    const name = `${user.emri} ${user.mbiemri}`
    if (user.aktiv) {
      if (!window.confirm(t('admin.confirmDeactivate', { name }))) return
      return act(() => api.patch(`/admin/perdorues/${user.id}`, { aktiv: false }), t('admin.deactivated', { name }))
    }
    return act(() => api.patch(`/admin/perdorues/${user.id}`, { aktiv: true }), t('admin.activated', { name }))
  }

  function remove(user) {
    const name = `${user.emri} ${user.mbiemri}`
    if (!window.confirm(t('admin.confirmDelete', { name }))) return
    return act(() => api.delete(`/admin/perdorues/${user.id}`), t('admin.deleted', { name }))
  }

  async function handleSaved(message) {
    setEditing(null)
    setNotice(message)
    await load()
  }

  const activeCount = users.filter((u) => u.aktiv).length

  return (
    <AppShell title={t('admin.title')} subtitle={t('admin.subtitle', { count: users.length, active: activeCount })}>
      <div className="flex items-center gap-2.5">
        <div className="flex-1">
          {notice && <Alert tone="green">{notice}</Alert>}
          {error && <Alert>{error}</Alert>}
        </div>
        <Button onClick={() => { setNotice(''); setEditing('new') }}>{t('admin.add')}</Button>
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

      <div className="overflow-x-auto rounded-card border border-line bg-white">
        <table className="w-full min-w-[860px] border-collapse text-left" data-testid="perdoruesit">
          <thead className="bg-sunken">
            <tr className="text-eyebrow font-bold text-ink-2 uppercase">
              <th className="px-5 py-[13px]">{t('admin.name')}</th>
              <th className="px-3 py-[13px]">{t('common.email')}</th>
              <th className="w-[100px] px-3 py-[13px] text-center">{t('admin.role')}</th>
              <th className="px-3 py-[13px]">{t('admin.jobTitle')}</th>
              <th className="w-[100px] px-3 py-[13px] text-center">{t('admin.status')}</th>
              <th className="px-5 py-[13px] text-right">{t('admin.actions')}</th>
            </tr>
          </thead>
          <tbody>
            {loading && (
              <tr>
                <td colSpan={6} className="px-5 py-12 text-center text-meta text-ink-2">{t('common.loading')}</td>
              </tr>
            )}
            {users.map((u) => (
              <tr key={u.id} className="border-t border-line" data-email={u.email}>
                <td className="px-5 py-3.5 whitespace-nowrap">
                  <div className="text-body font-semibold text-ink">
                    {u.emri} {u.mbiemri}
                    {u.id === me.id && <span className="font-normal text-ink-2"> {t('common.you')}</span>}
                  </div>
                  <div className="text-caption text-ink-2">{t('admin.createdAt', { date: dateTime(u.created_at) })}</div>
                </td>
                <td className="px-3 py-3.5 text-meta text-ink-2">{u.email}</td>
                <td className="px-3 py-3.5 text-center">
                  <Pill tone={ROLE_TONE[u.role]}>{t(`roles.${u.role}`)}</Pill>
                </td>
                <td className="px-3 py-3.5 text-meta text-ink-2">{u.titulli ?? '—'}</td>
                <td className="px-3 py-3.5 text-center">
                  <Pill tone={u.aktiv ? 'green' : 'neutral'}>{u.aktiv ? t('admin.active') : t('admin.inactive')}</Pill>
                </td>
                <td className="px-5 py-3.5">
                  <div className="flex justify-end gap-2">
                    <Button size="sm" variant="secondary" onClick={() => { setNotice(''); setEditing(u) }}>
                      {t('admin.edit')}
                    </Button>
                    {u.id !== me.id && (
                      <>
                        <Button size="sm" variant={u.aktiv ? 'destructive' : 'soft'} onClick={() => toggleActive(u)}>
                          {u.aktiv ? t('admin.deactivate') : t('admin.activate')}
                        </Button>
                        <Button size="sm" variant="destructive" onClick={() => remove(u)}>
                          {t('admin.delete')}
                        </Button>
                      </>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </AppShell>
  )
}
