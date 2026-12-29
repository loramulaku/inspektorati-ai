import { Download, Printer } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import { TABLE } from '../../components/table'
import { Alert, Button, Card, Field, Input, ScrollX, Stema } from '../../components/ui'
import { localDay } from '../../utils/date'
import { downloadFile } from '../../utils/download'
import { bucketLabel, exportName, filterParams, shortDate } from '../evidenca/helpers'

/* "Raporti statistikor" (director, admin): the deadline-compliance numbers of a period,
   laid out like the officer's official sheet, with the signature block and PDF / Excel.
   STEP 42: "Printo" prints the report alone (index.css, .raporti-print): no sidebar, header or buttons, A4
   portrait, a heading with the municipality, the period and the day it was printed, the tables on the page width,
   and the page numbers at the foot of each page. */

const yearStart = () => `${new Date().getFullYear()}-01-01`
// STEP 43: the local day — the UTC one (toISOString) printed yesterday's date and ended the period a day early
// between midnight and 01:00 in Kosovo
const today = () => localDay()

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
      <Card className="print:hidden" data-testid="raporti-periudha">
        <div className="flex flex-wrap items-end gap-3">
          <Field label={t('report.from')} htmlFor="r-nga">
            <Input id="r-nga" type="date" value={period.nga} onChange={set('nga')} />
          </Field>
          <Field label={t('report.to')} htmlFor="r-deri">
            <Input id="r-deri" type="date" value={period.deri} onChange={set('deri')} />
          </Field>
          <div className="flex flex-1 flex-wrap justify-end gap-2">
            <Button size="sm" variant="outline" onClick={() => window.print()} disabled={!report} data-testid="printo-raportin">
              <Printer size={15} aria-hidden="true" />
              {t('report.print')}
            </Button>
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
        <Card className="raporti-print mx-auto w-full max-w-[820px] gap-5 !px-8 !py-7" data-testid="raporti">
          {/* only on paper: who issues it, for which period, printed when */}
          <div className="raporti-print-koka hidden items-center gap-4 border-b-2 border-ink pb-3 print:flex" data-testid="raporti-koka">
            <Stema className="h-14" />
            <div className="flex flex-1 flex-col">
              <span className="text-caption font-semibold">{t('report.printState')}</span>
              <span className="text-body font-bold">{t('brand.municipality')}</span>
              <span className="text-caption">{t('report.printOffice')}</span>
            </div>
            <div className="flex flex-col text-right text-caption">
              <span>{t('report.periodLabel', { period: periodText(t, shownPeriod) })}</span>
              <span>{t('report.printedOn', { date: shortDate(today()) })}</span>
            </div>
          </div>
          <div className="text-center">
            <h2 className="text-card-title font-bold text-ink">{t('report.title')}</h2>
            <p className="text-meta text-ink-2">{t('report.periodLabel', { period: periodText(t, shownPeriod) })}</p>
          </div>
          <ScrollX label={t('report.title')}>
          <table className={`${TABLE.table} min-w-[420px] text-body`} data-testid="raporti-treguesit">
            <thead>
              <tr className="text-meta text-ink-2">
                <th className="px-2 py-2 font-semibold">{t('report.indicator')}</th>
                <th className="num px-2 py-2 font-semibold">{t('report.count')}</th>
              </tr>
            </thead>
            <tbody>
              {[
                ['directed', report.te_drejtuara],
                ['reviewed', report.te_shqyrtuara],
                ['reviewedWithin', report.brenda_afatit],
              ].map(([key, value]) => (
                <tr key={key} data-row={key}>
                  <td className="px-2 py-2">{t(`report.${key}`)}</td>
                  <td className="num px-2 py-2 font-bold">{value}</td>
                </tr>
              ))}
            </tbody>
          </table>
          </ScrollX>
          <ScrollX label={t('report.category')}>
          <table className={`${TABLE.table} min-w-[520px] text-body`} data-testid="raporti-kategorite">
            <thead>
              <tr className="text-meta text-ink-2">
                <th className="px-2 py-2 font-semibold">{t('report.category')}</th>
                <th className="num px-2 py-2 font-semibold">{t('report.categoryCases')}</th>
                <th className="num px-2 py-2 font-semibold">{t('report.categoryDays')}</th>
                <th className="num px-2 py-2 font-semibold">{t('report.categoryOverdue')}</th>
              </tr>
            </thead>
            <tbody>
              {report.sipas_afatit.map((row) => (
                <tr key={row.afati} data-bucket={row.afati}>
                  <td className="px-2 py-2">{bucketLabel(t, row.afati)}</td>
                  <td className="num px-2 py-2">{row.lende}</td>
                  <td className="num px-2 py-2">{row.dite}</td>
                  <td className="num px-2 py-2">{row.jashte_afatit}</td>
                </tr>
              ))}
              <tr className="total" data-bucket="total">
                <td className="px-2 py-2">{t('report.total')}</td>
                <td className="num px-2 py-2">{report.totali.te_shqyrtuara}</td>
                <td className="num px-2 py-2">{report.totali.dite}</td>
                <td className="num px-2 py-2">{report.totali.jashte_afatit}</td>
              </tr>
            </tbody>
          </table>
          </ScrollX>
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
