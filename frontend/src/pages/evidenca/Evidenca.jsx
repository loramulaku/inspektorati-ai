import { Download, Pencil } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import { Alert, Button, Card, Field, Input, Pill, Select } from '../../components/ui'
import { downloadFile } from '../../utils/download'
import EvidencaDialog from './EvidencaDialog'
import { RESULTS, SUMMARY_RESULTS, bucketLabel, deadlineTone, exportName, filterParams, shortDate, yesNo } from './helpers'

/* "Evidenca e lëndëve" (director, admin): every kërkesë / ankesë with its legal deadline,
   the decision and whether it was taken within the deadline — the officer's Excel register,
   with its summary, filters and PDF / Excel export. */

const NO_FILTERS = { nga: '', deri: '', lloji: '', statusi: '', brenda_afatit: '' }
const RESULT_TONE = { miratuar: 'green', refuzuar: 'red', hedhur_poshte: 'neutral', pezulluar: 'amber', ne_proces: 'teal' }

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

function Summary({ summary }) {
  const { t } = useTranslation()
  const total = summary.totali
  return (
    <Card data-testid="evidenca-summary">
      <h2 className="text-card-title font-bold text-ink">{t('register.summary.title')}</h2>
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]">
        <dl className="grid grid-cols-2 gap-x-6 gap-y-2 sm:grid-cols-3">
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
        <div className="overflow-x-auto">
          <table className="w-full text-meta" data-testid="evidenca-buckets">
            <caption className="mb-1 text-left text-meta font-semibold text-ink">{t('register.summary.byDeadline')}</caption>
            <thead>
              <tr className="border-b border-line text-left text-ink-2">
                <th className="py-1.5 pr-3 font-semibold">{t('register.summary.deadline')}</th>
                <th className="py-1.5 pr-3 text-right font-semibold">{t('register.summary.cases')}</th>
                <th className="py-1.5 pr-3 text-right font-semibold">{t('register.summary.days')}</th>
                <th className="py-1.5 text-right font-semibold">{t('register.summary.overdue')}</th>
              </tr>
            </thead>
            <tbody>
              {summary.sipas_afatit.map((row) => (
                <tr key={row.afati} className="border-b border-line" data-bucket={row.afati}>
                  <td className="py-1.5 pr-3">{bucketLabel(t, row.afati)}</td>
                  <td className="py-1.5 pr-3 text-right">{row.lende}</td>
                  <td className="py-1.5 pr-3 text-right">{row.dite}</td>
                  <td className="py-1.5 text-right">{row.jashte_afatit}</td>
                </tr>
              ))}
              <tr className="font-bold" data-bucket="total">
                <td className="py-1.5 pr-3">{t('register.summary.totalRow')}</td>
                <td className="py-1.5 pr-3 text-right">{total.te_shqyrtuara}</td>
                <td className="py-1.5 pr-3 text-right">{total.dite}</td>
                <td className="py-1.5 text-right">{total.jashte_afatit}</td>
              </tr>
            </tbody>
          </table>
        </div>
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
  const [notice, setNotice] = useState('')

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

  function saved(message) {
    setEditing(null)
    setNotice(message)
    load(filters)
  }

  return (
    <AppShell title={t('register.title')} subtitle={t('register.subtitle')}>
      {notice && <Alert tone="green" onClose={() => setNotice('')}>{notice}</Alert>}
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
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="soft" onClick={() => download('pdf')} data-testid="export-pdf">
            <Download size={14} aria-hidden="true" />
            {t('register.exportPdf')}
          </Button>
          <Button size="sm" variant="soft" onClick={() => download('xlsx')} data-testid="export-xlsx">
            <Download size={14} aria-hidden="true" />
            {t('register.exportExcel')}
          </Button>
        </div>
      </Card>

      {data && <Summary summary={data.permbledhje} />}

      <Card className="!px-0" data-testid="evidenca">
        {!data && !error && <p className="px-5 text-meta text-ink-2">{t('common.loading')}</p>}
        {data?.rreshtat.length === 0 && <p className="px-5 text-body text-ink-2">{t('register.empty')}</p>}
        {data?.rreshtat.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[1100px] text-meta" data-testid="evidenca-table">
              <thead>
                <tr className="border-b border-line text-left align-bottom text-ink-2">
                  {['protocol', 'applicant', 'description', 'deadline', 'type', 'result', 'endDate', 'duration', 'within', 'officer', 'reference', 'actions'].map(
                    (column) => (
                      <th key={column} className="px-3 py-2 font-semibold first:pl-5 last:pr-5">
                        {t(`register.columns.${column}`)}
                      </th>
                    ),
                  )}
                </tr>
              </thead>
              <tbody>
                {data.rreshtat.map((row) => (
                  <tr key={`${row.burimi}-${row.id}`} className="border-b border-line align-top last:border-b-0" data-id={`${row.burimi}-${row.id}`}>
                    <td className="px-3 py-2.5 pl-5">
                      <div className="font-semibold text-ink">{row.numri_protokollit ?? '—'}</div>
                      <div className="text-caption text-ink-2">{row.numri_gjurmimit}</div>
                    </td>
                    <td className="px-3 py-2.5">
                      {row.parashtruesi}
                      {row.burimi === 'ankese' && <div className="text-caption text-ink-2">{t('register.appeal')}</div>}
                    </td>
                    <td className="max-w-[260px] px-3 py-2.5 text-ink-2">{row.pershkrimi}</td>
                    <td className="px-3 py-2.5">
                      <DeadlineNote row={row} />
                    </td>
                    <td className="px-3 py-2.5" data-testid="lloji">
                      {row.lloji_parashtreses?.emri ?? '—'}
                      {row.lloji_konfirmuar === false && (
                        <div className="mt-1" data-testid="pa-konfirmuar">
                          <Pill tone="amber">{t('submissionType.provisional')}</Pill>
                        </div>
                      )}
                    </td>
                    <td className="px-3 py-2.5" data-testid="rezultati">
                      <Pill tone={RESULT_TONE[row.rezultati]}>{t(`results.${row.rezultati}`)}</Pill>
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">{shortDate(row.data_perfundimit)}</td>
                    <td className="px-3 py-2.5">{row.kohezgjatja_dite ?? '—'}</td>
                    <td className="px-3 py-2.5" data-testid="brenda">
                      {yesNo(t, row.brenda_afatit)}
                    </td>
                    <td className="px-3 py-2.5">{row.zyrtari ? `${row.zyrtari.emri} ${row.zyrtari.mbiemri}` : '—'}</td>
                    <td className="px-3 py-2.5">{row.numri_references_dokumentit ?? '—'}</td>
                    <td className="px-3 py-2.5 pr-5">
                      <Button size="sm" variant="secondary" onClick={() => setEditing(row)} data-testid="ndrysho">
                        <Pencil size={14} aria-hidden="true" />
                        {t('register.edit')}
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {editing && <EvidencaDialog row={editing} types={types} officers={officers} onSaved={saved} onClose={() => setEditing(null)} />}
    </AppShell>
  )
}
