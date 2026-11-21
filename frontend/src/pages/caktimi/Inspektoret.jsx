import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import { Alert, Button, Card, Field, Input, Select } from '../../components/ui'
import { fullName } from './helpers'
import { StatePill } from './Pushimet'

/* "Inspektorët" (director): the inspectors (title, at work / on leave) and the
   form to register a new one, who joins the assignment rotation at once. */

const EMPTY = { emri: '', mbiemri: '', email: '', password: '', titull_id: '', telefoni: '', nr_karteles: '' }

export default function Inspektoret() {
  const { t } = useTranslation()
  const [inspectors, setInspectors] = useState(null)
  const [titles, setTitles] = useState([])
  const [form, setForm] = useState(EMPTY)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [saving, setSaving] = useState(false)

  const loadInspectors = useCallback(
    () =>
      api
        .get('/inspektore')
        .then((response) => setInspectors(response.data))
        .catch((err) => setError(errorMessage(err))),
    [],
  )

  useEffect(() => {
    loadInspectors()
    api
      .get('/tituj')
      .then((response) => {
        setTitles(response.data)
        // one title today: pre-select it
        if (response.data.length === 1) setForm((current) => ({ ...current, titull_id: String(response.data[0].id) }))
      })
      .catch((err) => setError(errorMessage(err)))
  }, [loadInspectors])

  const update = (field) => (event) => setForm((current) => ({ ...current, [field]: event.target.value }))

  async function submit(event) {
    event.preventDefault()
    setError('')
    setNotice('')
    if (!form.emri.trim() || !form.mbiemri.trim() || !form.email.trim() || !form.password || !form.titull_id) {
      setError(t('registerInspector.missing'))
      return
    }
    setSaving(true)
    try {
      const { data } = await api.post('/drejtor/inspektore', {
        emri: form.emri.trim(),
        mbiemri: form.mbiemri.trim(),
        email: form.email.trim(),
        password: form.password,
        titull_id: Number(form.titull_id),
        telefoni: form.telefoni.trim() || null,
        nr_karteles: form.nr_karteles.trim() || null,
      })
      setNotice(t('registerInspector.done', { name: `${data.emri} ${data.mbiemri}` }))
      setForm({ ...EMPTY, titull_id: titles.length === 1 ? String(titles[0].id) : '' })
      await loadInspectors()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <AppShell title={t('nav.inspectors')} subtitle={t('registerInspector.subtitle')}>
      {notice && <Alert tone="green">{notice}</Alert>}
      {error && <Alert>{error}</Alert>}
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_420px] lg:items-start">
        <Card data-testid="inspektoret">
          <h2 className="text-card-title font-bold text-ink">{t('leave.inspectors')}</h2>
          {!inspectors && !error && <p className="text-meta text-ink-2">{t('common.loading')}</p>}
          {inspectors?.length === 0 && <p className="text-body text-ink-2">{t('leave.noInspectors')}</p>}
          <ul className="flex flex-col">
            {inspectors?.map((inspector) => (
              <li key={inspector.id} className="flex items-center gap-3 border-b border-line py-2.5 last:border-b-0" data-id={inspector.id}>
                <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <span className="text-body font-semibold text-ink">{fullName(inspector)}</span>
                  <span className="truncate text-caption text-ink-2">
                    {inspector.email}
                    {inspector.titulli ? ` · ${inspector.titulli}` : ''}
                    {inspector.nr_karteles ? ` · ${t('cardNumber.short')} ${inspector.nr_karteles}` : ''}
                  </span>
                </span>
                <StatePill inspector={inspector} />
              </li>
            ))}
          </ul>
        </Card>

        <Card>
          <h2 className="text-card-title font-bold text-ink">{t('registerInspector.title')}</h2>
          <form onSubmit={submit} className="flex flex-col gap-3.5" noValidate>
            <div className="grid gap-3.5 sm:grid-cols-2">
              <Field label={t('admin.name')} htmlFor="r-emri">
                <Input id="r-emri" value={form.emri} onChange={update('emri')} autoComplete="off" />
              </Field>
              <Field label={t('admin.surname')} htmlFor="r-mbiemri">
                <Input id="r-mbiemri" value={form.mbiemri} onChange={update('mbiemri')} autoComplete="off" />
              </Field>
            </div>
            <Field label={t('common.email')} htmlFor="r-email">
              <Input id="r-email" type="email" value={form.email} onChange={update('email')} placeholder={t('login.emailPlaceholder')} autoComplete="off" />
            </Field>
            <Field label={t('admin.initialPassword')} htmlFor="r-password" hint={t('admin.passwordHint')}>
              <Input id="r-password" type="password" value={form.password} onChange={update('password')} autoComplete="new-password" />
            </Field>
            <Field label={t('registerInspector.jobTitle')} htmlFor="r-titulli">
              <Select id="r-titulli" value={form.titull_id} onChange={update('titull_id')}>
                <option value="">{t('registerInspector.chooseTitle')}</option>
                {titles.map((title) => (
                  <option key={title.id} value={title.id}>
                    {title.emri}
                  </option>
                ))}
              </Select>
            </Field>
            <div className="grid gap-3.5 sm:grid-cols-2">
              <Field label={t('admin.phone')} optional htmlFor="r-telefoni">
                <Input id="r-telefoni" value={form.telefoni} onChange={update('telefoni')} placeholder="044 123 456" />
              </Field>
              <Field label={t('cardNumber.label')} optional htmlFor="r-kartela" hint={t('cardNumber.hint')}>
                <Input id="r-kartela" value={form.nr_karteles} onChange={update('nr_karteles')} maxLength={40} autoComplete="off" />
              </Field>
            </div>
            <div>
              <Button type="submit" disabled={saving}>
                {saving ? t('registerInspector.submitting') : t('registerInspector.submit')}
              </Button>
            </div>
          </form>
        </Card>
      </div>
    </AppShell>
  )
}
