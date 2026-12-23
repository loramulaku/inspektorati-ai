import { FileStack, FileText, Users } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { api, errorMessage } from '../../api/client'
import { useAuth } from '../../auth/useAuth'
import AppShell from '../../components/AppShell'
import { Alert, Button, Card, EmptyState, Field, Loading, Pill, Select } from '../../components/ui'
import { statusTone } from '../../labels'
import { dateTime } from '../../utils/date'
import { todayIso } from '../caktimi/helpers'
import { KINDS, periodDay, periodText, pickerValue } from './helpers'
import PeriodPicker from './PeriodPicker'

/* "Raportet e punës" (STEP 30), director and admin: for a type and a period, every inspector with
   the status of their report (Draft / Dërguar / Pranuar / Kthyer për korrigjim / Pa dorëzuar).
   The director opens a report to accept it or return it, and makes the directorate's consolidated
   six-month / annual report. The admin only reads. The type and period stay in the address. */
export default function RaportetDrejtori() {
  const { t } = useTranslation()
  const { user } = useAuth()
  const navigate = useNavigate()
  const today = todayIso()
  const [params, setParams] = useSearchParams()
  const kind = KINDS.includes(params.get('lloji')) ? params.get('lloji') : 'javor'
  const day = params.get('data') || today
  const [picked, setPicked] = useState(() => pickerValue(day))
  const [overview, setOverview] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const director = user.role === 'drejtor'

  useEffect(() => {
    let cancelled = false
    api
      .get('/raportet', { params: { lloji: kind, data: day } })
      .then((response) => !cancelled && setOverview(response.data))
      .catch((err) => !cancelled && setError(errorMessage(err)))
    return () => {
      cancelled = true
    }
  }, [kind, day])

  const show = (nextKind, value) => {
    setOverview(null)
    setParams({ lloji: nextKind, data: periodDay(nextKind, value) }, { replace: true })
  }

  async function consolidated() {
    setBusy(true)
    try {
      const response = await api.post('/raportet/drejtoria', { lloji: kind, data: overview.periudha_nga })
      navigate(`/raportet/${response.data.raport.id}`)
    } catch (err) {
      setError(errorMessage(err))
      setBusy(false)
    }
  }

  return (
    <AppShell section="nav.workReports" title={t('reports.title')} subtitle={t('reports.subtitle')}>
      {error && <Alert onClose={() => setError('')}>{error}</Alert>}

      <Card>
        <div className="flex flex-wrap items-end gap-3">
          <Field label={t('reports.type')} htmlFor="raportet-lloji">
            <Select id="raportet-lloji" value={kind} onChange={(event) => show(event.target.value, picked)} className="min-w-[220px]">
              {KINDS.map((lloji) => (
                <option key={lloji} value={lloji}>
                  {t(`reports.kind.${lloji}`)}
                </option>
              ))}
            </Select>
          </Field>
          <PeriodPicker kind={kind} value={picked} today={today} idPrefix="raportet" onChange={(value) => {
            setPicked(value)
            show(kind, value)
          }} />
          {overview && (
            <p className="pb-3 text-body font-semibold text-ink" data-testid="periudha">
              {t('reports.period')}: {periodText(t, overview.periudha_nga, overview.periudha_deri)}
            </p>
          )}
        </div>
      </Card>

      {!overview && !error && <Loading />}

      {overview && kind !== 'javor' && (director || overview.konsoliduar) && (
        <Card data-testid="konsoliduar">
          <div className="flex flex-wrap items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-full bg-primary-tint text-primary">
              <FileStack size={18} aria-hidden="true" />
            </span>
            <span className="flex min-w-0 flex-1 flex-col">
              <span className="text-body font-semibold text-ink">{t('reports.consolidated')}</span>
              <span className="text-meta text-ink-2">{t('reports.consolidatedHint')}</span>
            </span>
            {overview.konsoliduar ? (
              <Button variant="secondary" to={`/raportet/${overview.konsoliduar.id}`} data-testid="hap-konsoliduar">
                {t('reports.openConsolidated')}
              </Button>
            ) : (
              <span className="flex flex-col items-end gap-1">
                <Button onClick={consolidated} disabled={busy} data-testid="gjenero-konsoliduar">
                  {busy ? t('reports.generating') : t('reports.generateConsolidated')}
                </Button>
                {busy && (
                  <span role="status" className="text-caption text-ink-2" data-testid="duke-gjeneruar">
                    {t('reports.generatingHint')}
                  </span>
                )}
              </span>
            )}
          </div>
        </Card>
      )}

      {overview && (
        <Card data-testid="raportet-inspektoret">
          {overview.inspektoret.length === 0 && <EmptyState icon={Users} title={t('reports.noInspectors')} />}
          <ul className="flex flex-col">
            {overview.inspektoret.map((row) => (
              <li key={row.id} data-testid="inspektori-raport" data-id={row.id} data-statusi={row.statusi} className="flex flex-wrap items-center gap-3 border-b border-line py-2.5 last:border-b-0">
                <span className="min-w-0 flex-1 text-body font-semibold text-ink">{row.emri}</span>
                {row.raport?.derguar_at && (
                  <span className="text-caption text-ink-2">{t('reports.sentOn', { date: dateTime(row.raport.derguar_at) })}</span>
                )}
                <Pill tone={statusTone('raport', row.statusi)}>{t(`reports.status.${row.statusi}`)}</Pill>
                {row.raport ? (
                  <Button size="sm" variant="secondary" to={`/raportet/${row.raport.id}`} data-testid="hap-raport">
                    <FileText size={15} aria-hidden="true" />
                    {t('reports.openReport')}
                  </Button>
                ) : (
                  <span className="w-[150px]" aria-hidden="true" />
                )}
              </li>
            ))}
          </ul>
        </Card>
      )}
    </AppShell>
  )
}
