import { CalendarClock, FileText } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import { Alert, Button, Card, EmptyState, Loading, Pill, Select, Field } from '../../components/ui'
import { statusTone } from '../../labels'
import { dateTime } from '../../utils/date'
import { todayIso } from '../caktimi/helpers'
import { KINDS, periodDay, periodText, pickerValue } from './helpers'
import PeriodPicker from './PeriodPicker'

/* "Raportet e mia" (STEP 30): the three "Gjenero" buttons — highlighted with "Është koha" from the
   last working days of the period until the report is sent — another period, and the list of the
   inspector's reports. Generating a report that exists opens it. */
export default function RaportetEMia() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const today = todayIso()
  const [buttons, setButtons] = useState(null)
  const [reports, setReports] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [kind, setKind] = useState('javor')
  const [picked, setPicked] = useState(() => pickerValue(today))

  useEffect(() => {
    Promise.all([api.get('/raportet/statusi'), api.get('/raportet/te-mia')])
      .then(([status, mine]) => {
        setButtons(status.data)
        setReports(mine.data)
      })
      .catch((err) => setError(errorMessage(err)))
  }, [])

  async function generate(lloji, day) {
    setBusy(true)
    setError('')
    try {
      const response = await api.post('/raportet', { lloji, data: day })
      navigate(`/raportet/${response.data.raport.id}`)
    } catch (err) {
      setError(errorMessage(err))
      setBusy(false)
    }
  }

  return (
    <AppShell section="nav.myReports" title={t('reports.myTitle')} subtitle={t('reports.mySubtitle')}>
      {error && <Alert>{error}</Alert>}
      {!buttons && !error && <Loading />}

      {buttons && (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3" data-testid="butonat-raporteve">
          {KINDS.map((lloji) => {
            const button = buttons.find((b) => b.lloji === lloji)
            const due = button.eshte_koha
            return (
              <Card key={lloji} data-testid={`butoni-${lloji}`} data-time={due} className={due ? 'border-primary ring-[3px] ring-primary/15' : ''}>
                <div className="flex items-start justify-between gap-2">
                  <div className="flex flex-col gap-0.5">
                    <h2 className="text-card-title font-bold text-ink">{t(`reports.kind.${lloji}`)}</h2>
                    <p className="text-meta text-ink-2" data-testid={`periudha-${lloji}`}>
                      {periodText(t, button.periudha_nga, button.periudha_deri)}
                    </p>
                  </div>
                  {due && (
                    <span data-testid={`eshte-koha-${lloji}`} className="inline-flex items-center gap-1 rounded-pill bg-primary px-2.5 py-1 text-caption font-semibold text-white">
                      <CalendarClock size={13} aria-hidden="true" />
                      {t('reports.itsTime')}
                    </span>
                  )}
                </div>
                {button.raport && (
                  <span className="self-start">
                    <Pill tone={statusTone('raport', button.raport.status)}>{t(`reports.status.${button.raport.status}`)}</Pill>
                  </span>
                )}
                {!button.ka_perfunduar && (
                  <p className="text-caption font-medium text-warning" data-testid={`pa-perfunduar-${lloji}`}>
                    {t('reports.notEnded')}
                  </p>
                )}
                <Button
                  variant={due ? 'primary' : 'secondary'}
                  onClick={() => generate(lloji, button.periudha_nga)}
                  disabled={busy}
                  data-testid={`gjenero-${lloji}`}
                  className="mt-auto"
                >
                  <FileText size={16} aria-hidden="true" />
                  {button.raport ? t('reports.openReport') : t(`reports.generate.${lloji}`)}
                </Button>
              </Card>
            )
          })}
        </div>
      )}

      <Card data-testid="periudhe-tjeter">
        <h2 className="text-card-title font-bold text-ink">{t('reports.otherPeriod')}</h2>
        <div className="flex flex-wrap items-end gap-3">
          <Field label={t('reports.type')} htmlFor="periudha-lloji">
            <Select id="periudha-lloji" value={kind} onChange={(event) => setKind(event.target.value)} className="min-w-[220px]">
              {KINDS.map((lloji) => (
                <option key={lloji} value={lloji}>
                  {t(`reports.kind.${lloji}`)}
                </option>
              ))}
            </Select>
          </Field>
          <PeriodPicker kind={kind} value={picked} onChange={setPicked} today={today} />
          <Button onClick={() => generate(kind, periodDay(kind, picked))} disabled={busy} data-testid="gjenero-periudhe">
            {busy ? t('reports.generating') : t('reports.generateButton')}
          </Button>
        </div>
        {busy && (
          <p role="status" className="mt-2 text-caption text-ink-2" data-testid="duke-gjeneruar">
            {t('reports.generatingHint')}
          </p>
        )}
      </Card>

      <Card data-testid="raportet-e-mia">
        <h2 className="text-card-title font-bold text-ink">{t('reports.list')}</h2>
        {!reports && !error && <Loading />}
        {reports?.length === 0 && <EmptyState icon={FileText} title={t('reports.empty')} hint={t('reports.emptyHint')} />}
        {reports?.length > 0 && (
          <ul className="flex flex-col">
            {reports.map((report) => (
              <li key={report.id} data-testid="raport-rresht" data-id={report.id} className="flex flex-wrap items-center gap-3 border-b border-line py-2.5 last:border-b-0">
                <span className="flex min-w-0 flex-1 flex-col">
                  <span className="text-body font-semibold text-ink">{t(`reports.kind.${report.lloji}`)}</span>
                  <span className="text-meta text-ink-2">{periodText(t, report.periudha_nga, report.periudha_deri)}</span>
                </span>
                {report.derguar_at && <span className="text-caption text-ink-2">{t('reports.sentOn', { date: dateTime(report.derguar_at) })}</span>}
                <Pill tone={statusTone('raport', report.status)}>{t(`reports.status.${report.status}`)}</Pill>
                <Button size="sm" variant="secondary" to={`/raportet/${report.id}`}>
                  {t('reports.openReport')}
                </Button>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </AppShell>
  )
}
