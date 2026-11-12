import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import { Alert, Button, Card, Field, Input, Pill, Select, Textarea } from '../../components/ui'
import { LEAVE_TYPES, fullName, inspectorState, returnMark, shortDate, todayIso } from './helpers'

/* "Pushimet" (director): set an inspector's leave, record the actual return.
   On leave = not proposed and not pickable; back = available again at once. */

const EMPTY = { inspektori_id: '', lloji: 'vjetor', data_fillimit: '', data_parashikuar_kthimit: '', verejtje: '' }

export function StatePill({ inspector }) {
  const { t } = useTranslation()
  const state = inspectorState(inspector)
  if (state === 'inactive') return <Pill tone="neutral">{t('leave.inactive')}</Pill>
  if (state === 'leave') {
    return <Pill tone="amber">{t('leave.onLeaveUntil', { date: shortDate(inspector.pushimi.data_parashikuar_kthimit) })}</Pill>
  }
  return <Pill tone="green">{t('leave.working')}</Pill>
}

function ReturnForm({ leave, onSaved }) {
  const { t } = useTranslation()
  const [date, setDate] = useState(todayIso())
  const [note, setNote] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  async function save(event) {
    event.preventDefault()
    setError('')
    setSaving(true)
    try {
      await api.patch(`/pushim/${leave.id}/kthim`, { data_reale_kthimit: date, verejtje: note.trim() || null })
      onSaved()
    } catch (err) {
      setError(errorMessage(err))
      setSaving(false)
    }
  }

  return (
    <form onSubmit={save} className="flex flex-col gap-2" data-testid="kthimi">
      {error && <Alert>{error}</Alert>}
      <div className="flex flex-wrap items-end gap-2">
        <Field label={t('leave.actualReturn')} htmlFor={`kthimi-${leave.id}`}>
          <Input id={`kthimi-${leave.id}`} type="date" value={date} onChange={(e) => setDate(e.target.value)} className="w-[170px]" />
        </Field>
        <Field label={t('leave.note')} optional htmlFor={`kthimi-shenim-${leave.id}`}>
          <Input id={`kthimi-shenim-${leave.id}`} value={note} onChange={(e) => setNote(e.target.value)} />
        </Field>
        <Button type="submit" size="sm" disabled={saving || !date}>
          {saving ? t('common.saving') : t('leave.saveReturn')}
        </Button>
      </div>
    </form>
  )
}

export default function Pushimet() {
  const { t } = useTranslation()
  const [inspectors, setInspectors] = useState([])
  const [leaves, setLeaves] = useState([])
  const [form, setForm] = useState(EMPTY)
  const [returning, setReturning] = useState(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [saving, setSaving] = useState(false)
  const [loading, setLoading] = useState(true)

  const load = useCallback(
    () =>
      Promise.all([api.get('/inspektore'), api.get('/pushimet')])
        .then(([i, p]) => {
          setInspectors(i.data)
          setLeaves(p.data)
        })
        .catch((err) => setError(errorMessage(err)))
        .finally(() => setLoading(false)),
    [],
  )

  useEffect(() => {
    load()
  }, [load])

  const update = (field) => (event) => setForm((current) => ({ ...current, [field]: event.target.value }))

  async function saveLeave(event) {
    event.preventDefault()
    setError('')
    setNotice('')
    if (!form.inspektori_id || !form.data_fillimit || !form.data_parashikuar_kthimit) {
      setError(t('leave.missing'))
      return
    }
    setSaving(true)
    try {
      await api.post(`/inspektore/${form.inspektori_id}/pushim`, {
        lloji: form.lloji,
        data_fillimit: form.data_fillimit,
        data_parashikuar_kthimit: form.data_parashikuar_kthimit,
        verejtje: form.verejtje.trim() || null,
      })
      const inspector = inspectors.find((i) => String(i.id) === String(form.inspektori_id))
      setNotice(t('leave.saved', { name: fullName(inspector) }))
      setForm(EMPTY)
      await load()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  async function returned() {
    setReturning(null)
    setNotice(t('leave.returnSaved'))
    await load()
  }

  return (
    <AppShell title={t('leave.title')} subtitle={t('leave.subtitle')}>
      {notice && <Alert tone="green">{notice}</Alert>}
      {error && <Alert>{error}</Alert>}

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_420px] lg:items-start">
        <Card data-testid="inspektoret">
          <h2 className="text-card-title font-bold text-ink">{t('leave.inspectors')}</h2>
          {loading && <p className="text-meta text-ink-2">{t('common.loading')}</p>}
          {!loading && inspectors.length === 0 && <p className="text-body text-ink-2">{t('leave.noInspectors')}</p>}
          <ul className="flex flex-col">
            {inspectors.map((inspector) => (
              <li key={inspector.id} className="flex items-center gap-3 border-b border-line py-2.5 last:border-b-0" data-id={inspector.id}>
                <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <span className="text-body font-semibold text-ink">{fullName(inspector)}</span>
                  <span className="truncate text-caption text-ink-2">{inspector.email}</span>
                </span>
                <StatePill inspector={inspector} />
              </li>
            ))}
          </ul>
        </Card>

        <Card>
          <h2 className="text-card-title font-bold text-ink">{t('leave.setLeave')}</h2>
          <form onSubmit={saveLeave} className="flex flex-col gap-3.5" noValidate>
            <Field label={t('leave.inspector')} htmlFor="p-inspektori">
              <Select id="p-inspektori" value={form.inspektori_id} onChange={update('inspektori_id')}>
                <option value="">{t('leave.chooseInspector')}</option>
                {inspectors.filter((i) => i.aktiv).map((i) => (
                  <option key={i.id} value={i.id}>
                    {fullName(i)}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label={t('leave.type')} htmlFor="p-lloji">
              <Select id="p-lloji" value={form.lloji} onChange={update('lloji')}>
                {LEAVE_TYPES.map((type) => (
                  <option key={type} value={type}>
                    {t(`leaveTypes.${type}`)}
                  </option>
                ))}
              </Select>
            </Field>
            <div className="grid gap-3.5 sm:grid-cols-2">
              <Field label={t('leave.start')} htmlFor="p-fillimi">
                <Input id="p-fillimi" type="date" value={form.data_fillimit} onChange={update('data_fillimit')} />
              </Field>
              <Field label={t('leave.expectedReturn')} htmlFor="p-kthimi">
                <Input id="p-kthimi" type="date" value={form.data_parashikuar_kthimit} onChange={update('data_parashikuar_kthimit')} />
              </Field>
            </div>
            <Field label={t('leave.note')} optional htmlFor="p-verejtje">
              <Textarea id="p-verejtje" value={form.verejtje} onChange={update('verejtje')} className="h-[72px]" />
            </Field>
            <Button type="submit" disabled={saving}>
              {saving ? t('common.saving') : t('leave.save')}
            </Button>
          </form>
        </Card>
      </div>

      <Card data-testid="pushimet">
        <h2 className="text-card-title font-bold text-ink">{t('leave.history')}</h2>
        {!loading && leaves.length === 0 && <p className="text-body text-ink-2">{t('leave.none')}</p>}
        {leaves.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] border-collapse text-left">
              <thead>
                <tr className="text-eyebrow font-bold text-ink-2 uppercase">
                  <th className="py-2 pr-3">{t('leave.inspector')}</th>
                  <th className="py-2 pr-3">{t('leave.type')}</th>
                  <th className="py-2 pr-3">{t('leave.period')}</th>
                  <th className="py-2">{t('leave.return')}</th>
                </tr>
              </thead>
              <tbody>
                {leaves.map((leave) => {
                  const mark = returnMark(leave)
                  return (
                    <tr key={leave.id} className="border-t border-line align-top" data-id={leave.id}>
                      <td className="py-3 pr-3 text-body font-semibold text-ink">{leave.inspektori}</td>
                      <td className="py-3 pr-3 text-meta text-ink-2">{t(`leaveTypes.${leave.lloji}`)}</td>
                      <td className="py-3 pr-3 text-meta text-ink-2">
                        {shortDate(leave.data_fillimit)} – {shortDate(leave.data_parashikuar_kthimit)}
                      </td>
                      <td className="py-3">
                        {mark ? (
                          <div className="flex flex-col gap-1" data-testid="kthimi-shenja">
                            <span className="flex items-center gap-2 text-meta text-ink">
                              {shortDate(leave.data_reale_kthimit)}
                              <Pill tone={mark.tone}>
                                {mark.symbol} {t(mark.key)}
                              </Pill>
                            </span>
                            {leave.verejtje && <span className="text-caption text-ink-2">{leave.verejtje}</span>}
                          </div>
                        ) : returning === leave.id ? (
                          <ReturnForm leave={leave} onSaved={returned} />
                        ) : (
                          <div className="flex items-center gap-2.5">
                            <span className="text-meta text-ink-2">{t('leave.notBack')}</span>
                            <Button size="sm" variant="soft" onClick={() => setReturning(leave.id)}>
                              {t('leave.recordReturn')}
                            </Button>
                          </div>
                        )}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </AppShell>
  )
}
