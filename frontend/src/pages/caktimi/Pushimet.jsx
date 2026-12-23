import { CalendarDays } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import { Alert, Button, Card, Field, Input, Pill, Select, Textarea } from '../../components/ui'
import { LEAVE_TYPES, fullName, inspectorState, leaveDatesProblem, shortDate, todayIso } from './helpers'
import { useToast } from '../../components/Toast'
import { addDays, parseMonth } from '../pushimet/calendar'

/* "Pushimet" (director): set an inspector's leave. STEP 29: the leaves themselves, and recording a
   return, are in "Kalendari i pushimeve" (a day there is not clickable, STEP 36).
   On leave = not proposed and not pickable; back = available again at once.
   STEP 36: past days are disabled in the pickers: the start is today or later, the expected return
   after the start (the server refuses them too). */

export const CALENDAR_PATH = '/drejtor/pushimet/kalendari'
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

export default function Pushimet() {
  const { t } = useTranslation()
  const [inspectors, setInspectors] = useState([])
  const [form, setForm] = useState(EMPTY)
  const today = todayIso()
  const [error, setError] = useState('')
  const toast = useToast()
  const [saving, setSaving] = useState(false)
  const [loading, setLoading] = useState(true)


  const load = useCallback(
    () =>
      api
        .get('/inspektore')
        .then((response) => setInspectors(response.data))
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
    if (!form.inspektori_id || !form.data_fillimit || !form.data_parashikuar_kthimit) {
      setError(t('leave.missing'))
      return
    }
    const problem = leaveDatesProblem(form, todayIso())
    if (problem) {
      setError(t(problem))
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
      const month = parseMonth(form.data_fillimit)
      const to = month ? `${CALENDAR_PATH}?muaji=${form.data_fillimit.slice(0, 7)}` : CALENDAR_PATH
      toast(t('leave.saved', { name: fullName(inspector) }), { to, label: t('calendar.title') })
      setForm(EMPTY)
      await load()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <AppShell
      section="nav.leave"
      title={t('leave.title')}
      subtitle={t('leave.subtitle')}
      actions={
        <Button to={CALENDAR_PATH} data-testid="kalendari-link">
          <CalendarDays size={18} aria-hidden="true" />
          {t('leave.openCalendar')}
        </Button>
      }
    >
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
                <Input
                  id="p-fillimi"
                  type="date"
                  value={form.data_fillimit}
                  min={today}
                  invalid={form.data_fillimit !== '' && form.data_fillimit < today}
                  onChange={update('data_fillimit')}
                />
              </Field>
              <Field label={t('leave.expectedReturn')} htmlFor="p-kthimi">
                <Input
                  id="p-kthimi"
                  type="date"
                  value={form.data_parashikuar_kthimit}
                  min={addDays(form.data_fillimit && form.data_fillimit > today ? form.data_fillimit : today, 1)}
                  invalid={leaveDatesProblem(form, today) === 'leave.returnAfterStart'}
                  onChange={update('data_parashikuar_kthimit')}
                />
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
    </AppShell>
  )
}
