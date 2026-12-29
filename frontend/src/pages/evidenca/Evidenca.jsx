import { Download, Pencil, TableProperties } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import { TABLE } from '../../components/table'
import { Alert, Button, Card, EmptyState, Field, Input, Loading, Pill, ScrollX, Select, TableFrame } from '../../components/ui'
import { downloadFile } from '../../utils/download'
import EvidencaDialog from './EvidencaDialog'
import { RESULTS, SUMMARY_RESULTS, bucketLabel, deadlineTone, exportName, filterParams, shortDate, yesNo } from './helpers'
import { useToast } from '../../components/Toast'
import { STATUS_TONES } from '../../labels'

/* "Evidenca e lëndëve" (director, admin): every kërkesë / ankesë with its legal deadline,
   the decision and whether it was taken within the deadline — the officer's Excel register,
   with its summary, filters and PDF / Excel export. STEP 42: the summary closes the page (as in the official
   register and its PDF); "Tabela përmbledhëse" at the top leads straight to it. */

const NO_FILTERS = { nga: '', deri: '', lloji: '', statusi: '', brenda_afatit: '' }
const RESULT_TONE = STATUS_TONES.rezultati

function DeadlineNote({ row }) {
  const { t } = useTranslation()
  const tone = deadlineTone(row.gjendja_afatit)
  return (
    <div className="flex flex-col items-start gap-1">
      <span>{row.afati_dite}</span>
      {tone && (
        <Pill tone={tone}>
          {row.dite_mbetur < 0 ? t('register.overdueBy', { count: -row.dite_mbetur }) : t('register.daysLeft', { count: row.dite_mbetur })}
        </Pill>
      )}
      {row.afat_shtyrje_data && <span className="text-caption text-ink-2">{t('register.extendedTo', { date: shortDate(row.afat_shtyrje_data) })}</span>}
    </div>
  )
}

const SUMMARY_ID = 'tabela-permbledhese'

/** STEP 42: "Tabela përmbledhëse" — the summary closes the register (as in the official sheet and its PDF);
    the button scrolls to it, gives it the focus (a screen reader reads its title) and marks it for a moment. */
function jumpToSummary(reduceMotion) {
  const target = document.getElementById(SUMMARY_ID)
  if (!target) return false
  target.scrollIntoView({ behavior: reduceMotion ? 'auto' : 'smooth', block: 'start' })
  target.focus({ preventScroll: true })
  window.history.replaceState(window.history.state, '', `#${SUMMARY_ID}`) // a link or a reload opens it there
  return true
}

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
  const [filters, setFilters] = useState(NO_FILTERS)
  const [data, setData] = useState(null)
  const [types, setTypes] = useState([])
  const [officers, setOfficers] = useState([])
  const [editing, setEditing] = useState(null)
  const [error, setError] = useState('')
  const toast = useToast()

  const latest = useRef(0)
  const load = useCallback((current) => {
    // only the latest request's answer is shown: a slower answer for earlier filters is ignored
    const request = ++latest.current
    return api
      .get('/evidenca', { params: filterParams(current) })
      .then((response) => request === latest.current && setData(response.data))
      .catch((err) => request === latest.current && setError(errorMessage(err)))
  }, [])

  useEffect(() => {
    load(filters)
  }, [filters, load])

  useEffect(() => {
    api.get('/llojet-parashtreses', { params: { te_gjitha: true } }).then(({ data: rows }) => setTypes(rows)).catch(() => setTypes([]))
    api.get('/evidenca/zyrtaret').then(({ data: rows }) => setOfficers(rows)).catch(() => setOfficers([]))
  }, [])

  const set = (field) => (event) => setFilters((current) => ({ ...current, [field]: event.target.value }))

  function download(extension) {
    setError('')
    const query = new URLSearchParams(filterParams(filters)).toString()
    downloadFile(`/evidenca/eksport.${extension}${query ? `?${query}` : ''}`, exportName('evidenca', filters, extension)).catch((err) =>
      setError(errorMessage(err)),
    )
  }

  const [marked, setMarked] = useState(false)
  const markTimer = useRef(null)
  const toSummary = useCallback(() => {
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    if (!jumpToSummary(reduce)) return
    setMarked(true)
    clearTimeout(markTimer.current)
    markTimer.current = setTimeout(() => setMarked(false), 2200)
  }, [])
  useEffect(() => () => clearTimeout(markTimer.current), [])
  // opened with #tabela-permbledhese (a link, a reload): straight to the summary once it is there
  const opened = useRef(false)
  useEffect(() => {
    if (!data || opened.current || window.location.hash !== `#${SUMMARY_ID}`) return
    opened.current = true
    toSummary()
  }, [data, toSummary])

  function saved(message) {
    setEditing(null)
    toast(message)
    load(filters)
  }

  return (
    <AppShell
      section="nav.register"
      title={t('register.title')}
      subtitle={t('register.subtitle')}
      actions={
        <>
          <Button size="sm" variant="outline" onClick={toSummary} disabled={!data} data-testid="te-permbledhja">
            <TableProperties size={15} aria-hidden="true" />
            {t('register.toSummary')}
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

      <Card data-testid="evidenca-filters">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <Field label={t('register.from')} htmlFor="f-nga">
            <Input id="f-nga" type="date" value={filters.nga} onChange={set('nga')} />
          </Field>
          <Field label={t('register.to')} htmlFor="f-deri">
            <Input id="f-deri" type="date" value={filters.deri} onChange={set('deri')} />
          </Field>
          <Field label={t('register.type')} htmlFor="f-lloji">
            <Select id="f-lloji" value={filters.lloji} onChange={set('lloji')}>
              <option value="">{t('register.allTypes')}</option>
              {types.map((type) => (
                <option key={type.id} value={type.id}>
                  {type.emri}
                </option>
              ))}
            </Select>
          </Field>
          <Field label={t('register.result')} htmlFor="f-statusi">
            <Select id="f-statusi" value={filters.statusi} onChange={set('statusi')}>
              <option value="">{t('register.allResults')}</option>
              {RESULTS.map((result) => (
                <option key={result} value={result}>
                  {t(`results.${result}`)}
                </option>
              ))}
            </Select>
          </Field>
          <Field label={t('register.within')} htmlFor="f-brenda">
            <Select id="f-brenda" value={filters.brenda_afatit} onChange={set('brenda_afatit')}>
              <option value="">{t('register.all')}</option>
              <option value="po">{t('register.yes')}</option>
              <option value="jo">{t('register.no')}</option>
            </Select>
          </Field>
        </div>
      </Card>

      <Card className={data?.rreshtat.length > 0 ? TABLE.card : ''} data-testid="evidenca">
        {!data && !error && <Loading />}
        {data?.rreshtat.length === 0 && <EmptyState title={t('register.empty')} hint={t('register.emptyHint')} />}
        {data?.rreshtat.length > 0 && (
          <TableFrame label={t('register.title')}>
            <table className={`${TABLE.table} min-w-[1100px] text-meta [&_thead_th]:whitespace-normal`} data-testid="evidenca-table">
              <thead className={TABLE.head}>
                <tr className={`${TABLE.headRow} align-bottom`}>
                  {['protocol', 'applicant', 'description', 'deadline', 'type', 'result', 'endDate', 'duration', 'within', 'officer', 'reference', 'actions'].map(
                    (column) => (
                      <th key={column} className={`${TABLE.th} ${column === 'duration' ? 'num' : ''}`}>
                        {t(`register.columns.${column}`)}
                      </th>
                    ),
                  )}
                </tr>
              </thead>
              <tbody>
                {data.rreshtat.map((row) => (
                  <tr key={`${row.burimi}-${row.id}`} data-id={`${row.burimi}-${row.id}`}>
                    <td className={TABLE.td}>
                      <div className="font-semibold text-ink">{row.numri_protokollit ?? '—'}</div>
                      <div className="text-caption text-ink-2">{row.numri_gjurmimit}</div>
                    </td>
                    <td className={TABLE.td}>
                      {row.parashtruesi}
                      {row.burimi === 'ankese' && <div className="text-caption text-ink-2">{t('register.appeal')}</div>}
                    </td>
                    <td className={`${TABLE.td} text-ink-2`}>
                      {/* a cell's max-width is ignored in a table: the text's own box limits it */}
                      <div className="wrap line-clamp-4 w-[240px]" title={row.pershkrimi}>{row.pershkrimi}</div>
                    </td>
                    <td className={TABLE.td}>
                      <DeadlineNote row={row} />
                    </td>
                    <td className={TABLE.td} data-testid="lloji">
                      {row.lloji_parashtreses?.emri ?? '—'}
                      {row.lloji_konfirmuar === false && (
                        <div className="mt-1" data-testid="pa-konfirmuar">
                          <Pill tone="amber">{t('submissionType.provisional')}</Pill>
                        </div>
                      )}
                    </td>
                    <td className={TABLE.td} data-testid="rezultati">
                      <Pill tone={RESULT_TONE[row.rezultati]}>{t(`results.${row.rezultati}`)}</Pill>
                    </td>
                    <td className={`${TABLE.td} date`}>{shortDate(row.data_perfundimit)}</td>
                    <td className={`${TABLE.td} num`}>{row.kohezgjatja_dite ?? '—'}</td>
                    <td className={TABLE.td} data-testid="brenda">
                      {yesNo(t, row.brenda_afatit)}
                    </td>
                    <td className={TABLE.td}>{row.zyrtari ? `${row.zyrtari.emri} ${row.zyrtari.mbiemri}` : '—'}</td>
                    <td className={TABLE.td}>{row.numri_references_dokumentit ?? '—'}</td>
                    <td className={TABLE.td}>
                      <Button size="sm" variant="secondary" onClick={() => setEditing(row)} data-testid="ndrysho">
                        <Pencil size={14} aria-hidden="true" />
                        {t('register.edit')}
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableFrame>
        )}
      </Card>

      {data && <Summary summary={data.permbledhje} marked={marked} />}

      {editing && <EvidencaDialog row={editing} types={types} officers={officers} onSaved={saved} onClose={() => setEditing(null)} />}
    </AppShell>
  )
}
