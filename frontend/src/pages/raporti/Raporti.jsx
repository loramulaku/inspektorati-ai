import { Download } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import { Alert, Button, Card, Field, Input } from '../../components/ui'
import { downloadFile } from '../../utils/download'
import { bucketLabel, exportName, filterParams, shortDate } from '../evidenca/helpers'

/* "Raporti statistikor" (director, admin): the deadline-compliance numbers of a period,
   laid out like the officer's official sheet, with the signature block and PDF / Excel. */

const yearStart = () => `${new Date().getFullYear()}-01-01`
const today = () => new Date().toISOString().slice(0, 10)

function periodText(t, { nga, deri }) {
  if (nga && deri) return `${shortDate(nga)} – ${shortDate(deri)}`
  if (nga) return `${shortDate(nga)} – ${shortDate(today())}`
  if (deri) return `– ${shortDate(deri)}`
  return t('report.allTime')
}

export default function Raporti() {
  const { t } = useTranslation()
  const [period, setPeriod] = useState({ nga: yearStart(), deri: today() })
  const [report, setReport] = useState(null)
  const [shownPeriod, setShownPeriod] = useState(period) // the period the numbers on screen belong to
  const [error, setError] = useState('')
  const latest = useRef(0)

  useEffect(() => {
    // only the latest request's answer is shown: a slower answer for an earlier period is ignored
    const request = ++latest.current
    api
      .get('/raporti', { params: filterParams(period) })
      .then((response) => {
        if (request !== latest.current) return
        setReport(response.data)
        setShownPeriod(period)
      })
      .catch((err) => request === latest.current && setError(errorMessage(err)))
  }, [period])

  const set = (field) => (event) => setPeriod((current) => ({ ...current, [field]: event.target.value }))

  function download(extension) {
    setError('')
    const query = new URLSearchParams(filterParams(period)).toString()
    downloadFile(`/raporti/eksport.${extension}${query ? `?${query}` : ''}`, exportName('raporti', period, extension)).catch((err) =>
      setError(errorMessage(err)),
    )
  }

  return (
    <AppShell section="nav.report" title={t('report.title')} subtitle={t('report.subtitle')}>
      {error && <Alert onClose={() => setError('')}>{error}</Alert>}
      <Card data-testid="raporti-periudha">
        <div className="flex flex-wrap items-end gap-3">
          <Field label={t('report.from')} htmlFor="r-nga">
            <Input id="r-nga" type="date" value={period.nga} onChange={set('nga')} />
          </Field>
          <Field label={t('report.to')} htmlFor="r-deri">
            <Input id="r-deri" type="date" value={period.deri} onChange={set('deri')} />
          </Field>
          <div className="flex flex-1 flex-wrap justify-end gap-2">
            <Button size="sm" variant="soft" onClick={() => download('pdf')} data-testid="export-pdf">
              <Download size={14} aria-hidden="true" />
              {t('report.exportPdf')}
            </Button>
            <Button size="sm" variant="soft" onClick={() => download('xlsx')} data-testid="export-xlsx">
              <Download size={14} aria-hidden="true" />
              {t('report.exportExcel')}
            </Button>
          </div>
        </div>
      </Card>

      {!report && !error && <p className="text-meta text-ink-2">{t('common.loading')}</p>}
      {report && (
        <Card className="mx-auto w-full max-w-[820px] gap-5 !px-8 !py-7" data-testid="raporti">
          <div className="text-center">
            <h2 className="text-card-title font-bold text-ink">{t('report.title')}</h2>
            <p className="text-meta text-ink-2">{t('report.periodLabel', { period: periodText(t, shownPeriod) })}</p>
          </div>
          <table className="w-full text-body" data-testid="raporti-treguesit">
            <thead>
              <tr className="border-b-2 border-line text-left text-meta text-ink-2">
                <th className="py-2 font-semibold">{t('report.indicator')}</th>
                <th className="py-2 text-right font-semibold">{t('report.count')}</th>
              </tr>
            </thead>
            <tbody>
              {[
                ['directed', report.te_drejtuara],
                ['reviewed', report.te_shqyrtuara],
                ['reviewedWithin', report.brenda_afatit],
              ].map(([key, value]) => (
                <tr key={key} className="border-b border-line" data-row={key}>
                  <td className="py-2">{t(`report.${key}`)}</td>
                  <td className="py-2 text-right font-bold">{value}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <table className="w-full text-body" data-testid="raporti-kategorite">
            <thead>
              <tr className="border-b-2 border-line text-left align-bottom text-meta text-ink-2">
                <th className="py-2 pr-3 font-semibold">{t('report.category')}</th>
                <th className="py-2 pr-3 text-right font-semibold">{t('report.categoryCases')}</th>
                <th className="py-2 pr-3 text-right font-semibold">{t('report.categoryDays')}</th>
                <th className="py-2 text-right font-semibold">{t('report.categoryOverdue')}</th>
              </tr>
            </thead>
            <tbody>
              {report.sipas_afatit.map((row) => (
                <tr key={row.afati} className="border-b border-line" data-bucket={row.afati}>
                  <td className="py-2 pr-3">{bucketLabel(t, row.afati)}</td>
                  <td className="py-2 pr-3 text-right">{row.lende}</td>
                  <td className="py-2 pr-3 text-right">{row.dite}</td>
                  <td className="py-2 text-right">{row.jashte_afatit}</td>
                </tr>
              ))}
              <tr className="font-bold" data-bucket="total">
                <td className="py-2 pr-3">{t('report.total')}</td>
                <td className="py-2 pr-3 text-right">{report.totali.te_shqyrtuara}</td>
                <td className="py-2 pr-3 text-right">{report.totali.dite}</td>
                <td className="py-2 text-right">{report.totali.jashte_afatit}</td>
              </tr>
            </tbody>
          </table>
          <div className="mt-8 grid gap-6 text-body text-ink sm:grid-cols-3" data-testid="raporti-nenshkrimi">
            {['signDate', 'signProtocol', 'signature'].map((key) => (
              <div key={key} className="flex flex-col gap-6">
                <span>{t(`report.${key}`)}</span>
                <span className="border-b border-ink" aria-hidden="true" />
              </div>
            ))}
          </div>
        </Card>
      )}
    </AppShell>
  )
}
