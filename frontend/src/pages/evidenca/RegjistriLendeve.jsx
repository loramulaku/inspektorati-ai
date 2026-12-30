import { ChevronDown, Download, Pencil, Printer, Search } from 'lucide-react'
import { Fragment, useState } from 'react'
import { useTranslation } from 'react-i18next'
import AppShell from '../../components/AppShell'
import { TABLE } from '../../components/table'
import { Alert, Button, Card, EmptyState, Field, IconButton, Input, Loading, Pill, Stema, TableFrame } from '../../components/ui'
import { useToast } from '../../components/Toast'
import { STATUS_TONES } from '../../labels'
import { localDay } from '../../utils/date'
import EvidencaDialog from './EvidencaDialog'
import Filtrat from './Filtrat'
import { deadlineTone, searchRows, shortDate, yesNo } from './helpers'
import useEvidenca from './useEvidenca'

/* "Regjistri i plotë i lëndëve" (STEP 44, /evidenca/regjistri): the officer's register table on its own page, with
   "← Evidenca e lëndëve", a search, the filters, "Printo" (the table alone, A4 landscape, with the Komuna, the
   period and the date) and the PDF / Excel export. The table fits the page width: the end date, the duration and
   "within the deadline" share one column, the officer and the reference another; on a smaller screen the
   description and the officer move into the row's details (the chevron). */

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

function Completion({ row }) {
  const { t } = useTranslation()
  return (
    <div className="flex flex-col items-start gap-0.5">
      <span className="date">{shortDate(row.data_perfundimit)}</span>
      {row.kohezgjatja_dite !== null && row.kohezgjatja_dite !== undefined && (
        <span className="text-caption text-ink-2">{t('register.days', { count: row.kohezgjatja_dite })}</span>
      )}
      <span className="text-caption text-ink-2">
        {t('register.columns.within')}: <b className="text-ink" data-testid="brenda">{yesNo(t, row.brenda_afatit)}</b>
      </span>
    </div>
  )
}

function Officer({ row }) {
  return (
    <div className="flex flex-col gap-0.5">
      <span>{row.zyrtari ? `${row.zyrtari.emri} ${row.zyrtari.mbiemri}` : '—'}</span>
      {row.numri_references_dokumentit && <span className="text-caption text-ink-2">{row.numri_references_dokumentit}</span>}
    </div>
  )
}

export default function RegjistriLendeve() {
  const { t } = useTranslation()
  const { filters, query, set, data, types, officers, error, setError, load, download } = useEvidenca()
  const [search, setSearch] = useState('')
  const [open, setOpen] = useState(() => new Set())
  const [editing, setEditing] = useState(null)
  const toast = useToast()
  const rows = data ? searchRows(data.rreshtat, search) : []
  const toggle = (id) =>
    setOpen((current) => {
      const next = new Set(current)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })

  function saved(message) {
    setEditing(null)
    toast(message)
    load()
  }

  const period = filters.nga || filters.deri ? `${shortDate(filters.nga) || '…'} – ${shortDate(filters.deri) || shortDate(localDay())}` : t('report.allTime')

  return (
    <AppShell
      section="nav.register"
      title={t('register.fullRegister')}
      subtitle={t('register.fullRegisterSubtitle')}
      back={`/evidenca${query ? `?${query}` : ''}`}
      crumbs={[{ label: t('register.title'), to: `/evidenca${query ? `?${query}` : ''}` }, { label: t('register.fullRegister') }]}
      fill="table"
      actions={
        <>
          <Button size="sm" variant="outline" onClick={() => window.print()} disabled={!data} data-testid="printo-regjistrin">
            <Printer size={15} aria-hidden="true" />
            {t('procesverbal.print')}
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
      <Filtrat filters={filters} set={set} types={types}>
        <div className="sm:col-span-2 lg:col-span-5">
          <Field label={t('register.search')} htmlFor="f-kerko">
            <div className="relative">
              <Search size={15} aria-hidden="true" className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-ink-2" />
              <Input id="f-kerko" type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder={t('register.searchPlaceholder')} className="pl-9" data-testid="regjistri-kerko" />
            </div>
          </Field>
        </div>
      </Filtrat>

      <Card className={`raporti-print regjistri-print ${rows.length > 0 ? `${TABLE.card} ${TABLE.fitCard}` : ''}`} data-testid="evidenca">
        {/* only on paper: who issues it, for which period, printed when */}
        <div className="hidden print:mb-3 print:flex print:items-center print:gap-3" data-testid="regjistri-koka">
          <Stema className="h-10" />
          <div className="flex flex-col text-meta">
            <b>{t('brand.municipality')}</b>
            <span>{t('register.fullRegister')} · {t('report.periodLabel', { period })}</span>
            <span>{t('report.printedOn', { date: shortDate(localDay()) })}</span>
          </div>
        </div>
        {!data && !error && <Loading />}
        {data && rows.length === 0 && <EmptyState title={t('register.empty')} hint={t('register.emptyHint')} />}
        {rows.length > 0 && (
          <TableFrame label={t('register.fullRegister')} className={TABLE.fitFrame}>
            <table className={`${TABLE.table} w-full text-meta [&_thead_th]:whitespace-normal`} data-testid="evidenca-table">
              <thead className={TABLE.head}>
                <tr className={`${TABLE.headRow} align-bottom`}>
                  <th className={TABLE.th}>{t('register.columns.protocol')}</th>
                  <th className={TABLE.th}>{t('register.columns.applicant')}</th>
                  <th className={`${TABLE.th} hidden xl:table-cell`}>{t('register.columns.description')}</th>
                  <th className={TABLE.th}>{t('register.columns.deadline')}</th>
                  <th className={TABLE.th}>{t('register.columns.type')}</th>
                  <th className={TABLE.th}>{t('register.columns.result')}</th>
                  <th className={TABLE.th}>{t('register.columns.completion')}</th>
                  <th className={`${TABLE.th} hidden 2xl:table-cell`}>{t('register.columns.officer')}</th>
                  <th className={`${TABLE.th} print:hidden`}>
                    <span className="sr-only">{t('register.columns.actions')}</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => {
                  const id = `${row.burimi}-${row.id}`
                  const expanded = open.has(id)
                  return (
                    <Fragment key={id}>
                      <tr data-id={id}>
                        <td className={TABLE.td}>
                          <div className="font-semibold text-ink">{row.numri_protokollit ?? '—'}</div>
                          <div className="text-caption text-ink-2">{row.numri_gjurmimit}</div>
                        </td>
                        <td className={TABLE.td}>
                          <div className="wrap">{row.parashtruesi}</div>
                          {row.burimi === 'ankese' && <div className="text-caption text-ink-2">{t('register.appeal')}</div>}
                        </td>
                        <td className={`${TABLE.td} hidden text-ink-2 xl:table-cell`}>
                          <div className="wrap line-clamp-3 max-w-[260px]" title={row.pershkrimi}>
                            {row.pershkrimi}
                          </div>
                        </td>
                        <td className={TABLE.td}>
                          <DeadlineNote row={row} />
                        </td>
                        <td className={TABLE.td} data-testid="lloji">
                          <div className="wrap">{row.lloji_parashtreses?.emri ?? '—'}</div>
                          {row.lloji_konfirmuar === false && (
                            <div className="mt-1" data-testid="pa-konfirmuar">
                              <Pill tone="amber">{t('submissionType.provisional')}</Pill>
                            </div>
                          )}
                        </td>
                        <td className={TABLE.td} data-testid="rezultati">
                          <Pill tone={RESULT_TONE[row.rezultati]}>{t(`results.${row.rezultati}`)}</Pill>
                        </td>
                        <td className={TABLE.td}>
                          <Completion row={row} />
                        </td>
                        <td className={`${TABLE.td} hidden 2xl:table-cell`}>
                          <Officer row={row} />
                        </td>
                        <td className={`${TABLE.td} print:hidden`}>
                          <div className="flex items-center gap-0.5">
                            <IconButton label={t('register.edit')} onClick={() => setEditing(row)} data-testid="ndrysho">
                              <Pencil size={16} aria-hidden="true" />
                            </IconButton>
                            <IconButton
                              label={expanded ? t('register.hideDetails') : t('register.showDetails')}
                              onClick={() => toggle(id)}
                              aria-expanded={expanded}
                              className="2xl:hidden"
                              data-testid="detajet"
                            >
                              <ChevronDown size={16} aria-hidden="true" className={`transition-transform ${expanded ? 'rotate-180' : ''}`} />
                            </IconButton>
                          </div>
                        </td>
                      </tr>
                      {expanded && (
                        <tr className="2xl:hidden" data-testid="rreshti-detajet">
                          <td colSpan={9} className={`${TABLE.td} bg-sunken`}>
                            <dl className="grid gap-x-6 gap-y-2 text-meta sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
                              <div className="xl:hidden">
                                <dt className="text-caption text-ink-2">{t('register.columns.description')}</dt>
                                <dd className="wrap">{row.pershkrimi}</dd>
                              </div>
                              <div>
                                <dt className="text-caption text-ink-2">{t('register.columns.officer')}</dt>
                                <dd>
                                  <Officer row={row} />
                                </dd>
                              </div>
                            </dl>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  )
                })}
              </tbody>
            </table>
          </TableFrame>
        )}
      </Card>

      {editing && <EvidencaDialog row={editing} types={types} officers={officers} onSaved={saved} onClose={() => setEditing(null)} />}
    </AppShell>
  )
}
