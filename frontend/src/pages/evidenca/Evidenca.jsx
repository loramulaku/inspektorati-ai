import { Download, TableProperties } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import AppShell from '../../components/AppShell'
import { TABLE } from '../../components/table'
import { Alert, Button, Card, Loading, ScrollX } from '../../components/ui'
import Filtrat from './Filtrat'
import { SUMMARY_RESULTS, bucketLabel } from './helpers'
import useEvidenca from './useEvidenca'

/* "Evidenca e lëndëve" (director, admin). STEP 44: the page opens with the summary table (tabela përmbledhëse) at
   the top; the full register (Nr. i protokollit, Parashtruesi, Përshkrimi, Afati, …) is its own page, "Regjistri i
   plotë i lëndëve" (/evidenca/regjistri), with its search, filters and print. The filters are shared (in the
   address), and the PDF / Excel export is on both pages. */

const SUMMARY_ID = 'tabela-permbledhese'

function Summary({ summary, marked }) {
  const { t } = useTranslation()
  const total = summary.totali
  return (
    <Card
      id={SUMMARY_ID}
      tabIndex={-1}
      aria-labelledby={`${SUMMARY_ID}-titulli`}
      data-marked={marked || undefined}
      className={`scroll-mt-20 outline-none transition-shadow duration-500 ${marked ? 'ring-[3px] ring-primary/45' : ''}`}
      data-testid="evidenca-summary"
    >
      <h2 id={`${SUMMARY_ID}-titulli`} className="text-card-title font-bold text-ink">{t('register.summary.title')}</h2>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
        <dl className="grid content-start grid-cols-2 gap-x-5 gap-y-2.5 sm:grid-cols-4">
          {SUMMARY_RESULTS.map((key) => (
            <div key={key} className="flex flex-col" data-testid={`sum-${key}`}>
              <dt className="text-caption text-ink-2">{t(`register.summaryResults.${key}`)}</dt>
              <dd className="text-card-title font-bold text-ink">{summary.sipas_rezultatit[key]}</dd>
            </div>
          ))}
          <div className="flex flex-col" data-testid="sum-average">
            <dt className="text-caption text-ink-2">{t('register.summary.average')}</dt>
            <dd className="text-card-title font-bold text-ink">
              {summary.mesatarja_vendosjes === null ? '—' : t('register.summary.averageValue', { value: summary.mesatarja_vendosjes })}
            </dd>
          </div>
          {[
            ['total', total.lende],
            ['decided', total.te_shqyrtuara],
            ['within', summary.brenda_afatit],
            ['outside', total.jashte_afatit],
            ['requests', summary.sipas_llojit.kerkese],
            ['complaints', summary.sipas_llojit.ankese],
          ].map(([key, value]) => (
            <div key={key} className="flex flex-col" data-testid={`sum-${key}`}>
              <dt className="text-caption text-ink-2">{t(`register.summary.${key}`)}</dt>
              <dd className="text-card-title font-bold text-ink">{value}</dd>
            </div>
          ))}
        </dl>
        <ScrollX label={t('register.summary.byDeadline')}>
          <table className={`${TABLE.table} min-w-[420px] text-meta`} data-testid="evidenca-buckets">
            <caption className="mb-1 text-left text-meta font-semibold text-ink">{t('register.summary.byDeadline')}</caption>
            <thead>
              <tr className="text-ink-2">
                <th className="px-2 py-1.5 font-semibold">{t('register.summary.deadline')}</th>
                <th className="num px-2 py-1.5 font-semibold">{t('register.summary.cases')}</th>
                <th className="num px-2 py-1.5 font-semibold">{t('register.summary.days')}</th>
                <th className="num px-2 py-1.5 font-semibold">{t('register.summary.overdue')}</th>
              </tr>
            </thead>
            <tbody>
              {summary.sipas_afatit.map((row) => (
                <tr key={row.afati} data-bucket={row.afati}>
                  <td className="px-2 py-1.5">{bucketLabel(t, row.afati)}</td>
                  <td className="num px-2 py-1.5">{row.lende}</td>
                  <td className="num px-2 py-1.5">{row.dite}</td>
                  <td className="num px-2 py-1.5">{row.jashte_afatit}</td>
                </tr>
              ))}
              <tr className="total" data-bucket="total">
                <td className="px-2 py-1.5">{t('register.summary.totalRow')}</td>
                <td className="num px-2 py-1.5">{total.te_shqyrtuara}</td>
                <td className="num px-2 py-1.5">{total.dite}</td>
                <td className="num px-2 py-1.5">{total.jashte_afatit}</td>
              </tr>
            </tbody>
          </table>
        </ScrollX>
      </div>
    </Card>
  )
}

export default function Evidenca() {
  const { t } = useTranslation()
  const { filters, query, set, data, types, error, setError, download } = useEvidenca()

  // opened with #tabela-permbledhese (an old link): the summary gets the focus and is marked for a moment
  const [marked, setMarked] = useState(false)
  const timer = useRef(null)
  const opened = useRef(false)
  const mark = useCallback(() => {
    const target = document.getElementById(SUMMARY_ID)
    if (!target) return
    target.focus({ preventScroll: true })
    setMarked(true)
    clearTimeout(timer.current)
    timer.current = setTimeout(() => setMarked(false), 2200)
  }, [])
  useEffect(() => () => clearTimeout(timer.current), [])
  useEffect(() => {
    if (!data || opened.current || window.location.hash !== `#${SUMMARY_ID}`) return
    opened.current = true
    mark()
  }, [data, mark])

  return (
    <AppShell
      section="nav.register"
      title={t('register.title')}
      subtitle={t('register.subtitle')}
      actions={
        <>
          <Button size="sm" variant="outline" to={`/evidenca/regjistri${query ? `?${query}` : ''}`} data-testid="regjistri-i-plote">
            <TableProperties size={15} aria-hidden="true" />
            {t('register.fullRegister')}
          </Button>
          <Button size="sm" variant="soft" onClick={() => download('pdf')} data-testid="export-pdf">
            <Download size={14} aria-hidden="true" />
            {t('register.exportPdf')}
          </Button>
          <Button size="sm" variant="soft" onClick={() => download('xlsx')} data-testid="export-xlsx">
            <Download size={14} aria-hidden="true" />
            {t('register.exportExcel')}
          </Button>
        </>
      }
    >
      {error && <Alert onClose={() => setError('')}>{error}</Alert>}
      {!data && !error && (
        <Card>
          <Loading />
        </Card>
      )}
      {data && <Summary summary={data.permbledhje} marked={marked} />}
      <Filtrat filters={filters} set={set} types={types} />
    </AppShell>
  )
}
