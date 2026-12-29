import { CheckCircle2, Eye, Plus, RefreshCw, Send, Trash2, Undo2 } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router-dom'
import { api, errorMessage } from '../../api/client'
import { useAuth } from '../../auth/useAuth'
import AppShell from '../../components/AppShell'
import { useToast } from '../../components/Toast'
import { TABLE } from '../../components/table'
import { Alert, Button, Card, EmptyState, Field, IconButton, Input, Loading, Pill, ReasonDialog, ScrollX, Select, TableFrame, Textarea, useConfirm } from '../../components/ui'
import { statusTone } from '../../labels'
import { panelPath } from '../../nav/back'
import { dateTime } from '../../utils/date'
import { shortDate } from '../caktimi/helpers'
import PdfShikuesi from '../procesverbal/PdfShikuesi'
import { CELLS, MANUAL_TYPES, addDaysIso, canEditRows, cellMark, figureLabel, figureTableRows, missingByInspector, periodText } from './helpers'

/* A work report (STEP 30): the weekly table of the official template, or the six-month / annual
   report (summary, figures from the system, main activities, challenges). Every text is editable
   until the report is sent and saved when the field is left; "Rifresko nga sistemi" never changes
   what was edited. "Shiko / Printo" shows the A4 PDF inside the app (always in Albanian). */
export default function Raporti() {
  const { id } = useParams()
  const { t } = useTranslation()
  const { user } = useAuth()
  const toast = useToast()
  const [ask, dialog] = useConfirm()
  const [report, setReport] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [refreshing, setRefreshing] = useState(false)
  const [viewing, setViewing] = useState(false)
  const [returning, setReturning] = useState(false)
  const [returnError, setReturnError] = useState('')

  const load = useCallback(() => {
    api
      .get(`/raportet/${id}`)
      .then((response) => setReport(response.data))
      .catch((err) => setError(errorMessage(err)))
  }, [id])

  useEffect(() => {
    load()
  }, [load])

  /** One request; the answer is the report as it is now. */
  // "Rifresko" may word the rows with the AI: it says so while it works (STEP 36)
  async function refresh() {
    setRefreshing(true)
    await run(() => api.post(`/raportet/${id}/rifresko`), t('reports.refreshed'))
    setRefreshing(false)
  }

  async function run(request, done) {
    setBusy(true)
    setError('')
    try {
      const response = await request()
      setReport(response.data.raport ?? response.data)
      if (done) toast(done)
      return true
    } catch (err) {
      setError(errorMessage(err))
      return false
    } finally {
      setBusy(false)
    }
  }

  const save = (body) => run(() => api.patch(`/raportet/${id}`, body))
  const saveRow = (rowId, body) => run(() => api.patch(`/raportet/${id}/rreshtat/${rowId}`, body))

  async function send() {
    const ok = await ask({ title: t('reports.sendTitle'), text: t('reports.sendText'), confirmLabel: t('reports.send'), tone: 'primary' })
    if (ok) await run(() => api.post(`/raportet/${id}/dergo`), t('reports.sent'))
  }

  async function sendBack(comment) {
    setReturnError('')
    try {
      const response = await api.post(`/raportet/${id}/kthe`, { koment: comment })
      setReport(response.data)
      setReturning(false)
      toast(t('reports.sentBack'))
    } catch (err) {
      setReturnError(errorMessage(err))
    }
  }

  const mine = user.role === 'inspektor'
  const listPath = mine ? '/inspektor/raportet' : '/raportet'
  const kindTitle = report ? t(`reports.kind.${report.lloji}`) : ''
  const shell = {
    title: report ? (report.konsoliduar ? t('reports.consolidated') : kindTitle) : t('reports.myTitle'),
    subtitle: report
      ? [periodText(t, report.periudha_nga, report.periudha_deri_shfaqur), report.inspektori?.emri].filter(Boolean).join(' · ')
      : '',
    back: listPath,
    crumbs: [
      { key: 'nav.panel', to: panelPath(user.role) },
      { key: mine ? 'nav.myReports' : 'nav.workReports', to: listPath },
      { text: report ? kindTitle : '…' },
    ],
  }

  if (!report) {
    return (
      <AppShell {...shell}>
        {error ? <Alert>{error}</Alert> : <Loading />}
      </AppShell>
    )
  }

  const editable = report.mund_te_ndryshohet
  const weekly = report.lloji === 'javor'

  return (
    <AppShell {...shell}>
      <div className="flex flex-col gap-4" data-testid="raporti" data-id={report.id} data-lloji={report.lloji} data-status={report.status}>
        {error && <Alert onClose={() => setError('')}>{error}</Alert>}

        {/* the status and the actions stay under the header while the report scrolls (STEP 37) */}
        <div className="sticky top-14 z-10 -mx-1 flex flex-wrap items-center gap-2 bg-page/95 px-1 py-2 backdrop-blur print:static" data-testid="raport-toolbar">
          <span data-testid="statusi-raportit">
            <Pill tone={statusTone('raport', report.status)}>{t(`reports.status.${report.status}`)}</Pill>
          </span>
          {report.derguar_at && <span className="text-meta text-ink-2">{t('reports.sentOn', { date: dateTime(report.derguar_at) })}</span>}
          {report.pranuar_nga && (
            <span className="text-meta text-ink-2" data-testid="pranuar-nga">
              {t('reports.acceptedBy', { name: report.pranuar_nga, date: dateTime(report.pranuar_at) })}
            </span>
          )}
          <div className="flex-1" />
          <Button size="sm" variant="secondary" onClick={() => setViewing(true)} data-testid="shiko-pdf">
            <Eye size={15} aria-hidden="true" />
            {t('reports.view')}
          </Button>
          {editable && (
            <Button size="sm" variant="secondary" onClick={refresh} disabled={busy} data-testid="rifresko">
              <RefreshCw size={15} aria-hidden="true" className={refreshing ? 'animate-spin' : ''} />
              {refreshing ? t('reports.refreshing') : t('reports.refresh')}
            </Button>
          )}
          {editable && !report.konsoliduar && (
            <Button size="sm" onClick={send} disabled={busy} data-testid="dergo">
              <Send size={15} aria-hidden="true" />
              {t('reports.send')}
            </Button>
          )}
          {report.mund_te_vendoset && (
            <>
              <Button size="sm" variant="destructive" onClick={() => setReturning(true)} disabled={busy} data-testid="kthe">
                <Undo2 size={15} aria-hidden="true" />
                {t('reports.sendBack')}
              </Button>
              <Button size="sm" onClick={() => run(() => api.post(`/raportet/${id}/prano`), t('reports.accepted'))} disabled={busy} data-testid="prano">
                <CheckCircle2 size={15} aria-hidden="true" />
                {t('reports.accept')}
              </Button>
            </>
          )}
        </div>

        {!report.ka_perfunduar && (
          <div data-testid="periudha-pa-perfunduar">
            <Alert tone="amber">
              <b>{t('reports.notEnded')}</b> — {t('reports.notEndedHint')}
            </Alert>
          </div>
        )}
        {report.status === 'kthyer' && report.koment_kthimi && (
          <div data-testid="koment-kthimi">
            <Alert>
              {t('reports.returnedNote')} “{report.koment_kthimi}”
            </Alert>
          </div>
        )}
        {mine && !editable && ['derguar', 'pranuar'].includes(report.status) && <Alert tone="teal">{t('reports.locked')}</Alert>}

        {weekly ? (
          <WeeklyTable report={report} editable={canEditRows(report)} onSaveRow={saveRow} onDelete={async (row) => {
            const ok = await ask({ title: t('reports.deleteTitle'), text: t('reports.deleteText', { date: shortDate(row.data) }), confirmLabel: t('reports.deleteRow') })
            if (ok) await run(() => api.delete(`/raportet/${id}/rreshtat/${row.id}`))
          }} />
        ) : (
          <PeriodSections report={report} editable={editable} onSave={save} />
        )}

        {weekly && canEditRows(report) && (
          <AddActivity report={report} busy={busy} onAdd={(body) => run(() => api.post(`/raportet/${id}/rreshtat`, body))} />
        )}

        <Card>
          <Field label={t('reports.notes')} htmlFor="raport-shenime" optional={editable}>
            <EditableText id="raport-shenime" value={report.shenime} editable={editable} onSave={(value) => save({ shenime: value })} rows={2} />
          </Field>
        </Card>
      </div>

      {viewing && (
        <PdfShikuesi
          path={`/raportet/${id}/pdf`}
          title={t('reports.pdfTitle', { kind: kindTitle, period: periodText(t, report.periudha_nga, report.periudha_deri_shfaqur) })}
          onClose={() => setViewing(false)}
        />
      )}
      {returning && (
        <ReasonDialog
          title={t('reports.sendBack')}
          label={t('reports.sendBackLabel')}
          confirmLabel={t('reports.sendBack')}
          error={returnError}
          onConfirm={sendBack}
          onClose={() => setReturning(false)}
        />
      )}
      {dialog}
    </AppShell>
  )
}

/** A text saved when the field is left (only if it changed); plain text once the report is locked.
    The box grows with its text, so a long cell is read whole, without a scrollbar. */
function EditableText({ id, value, editable, onSave, rows = 4, className = 'min-h-[96px]', testid, ...props }) {
  const [draft, setDraft] = useState(value ?? '')
  const [base, setBase] = useState(value ?? '')
  if ((value ?? '') !== base) {
    // the server's text changed (a refresh, another save): show it
    setBase(value ?? '')
    setDraft(value ?? '')
  }
  if (!editable) {
    return (
      <p id={id} data-testid={testid} className={`text-body whitespace-pre-line text-ink ${className}`}>
        {value || '—'}
      </p>
    )
  }
  return (
    <Textarea
      id={id}
      data-testid={testid}
      value={draft}
      rows={rows}
      onChange={(event) => setDraft(event.target.value)}
      onBlur={() => draft !== (value ?? '') && onSave(draft)}
      className={`h-auto field-sizing-content ${className}`}
      {...props}
    />
  )
}

const CELL_TINT = { suggested: 'bg-warning-bg/60 border-warning/40', edited: '', '': '' }

function WeeklyTable({ report, editable, onSaveRow, onDelete }) {
  const { t } = useTranslation()
  const rows = report.rreshtat
  if (rows.length === 0) {
    return (
      <Card>
        <EmptyState title={t('reports.noRows')} hint={t('reports.noRowsHint')} testid="pa-rreshta" />
      </Card>
    )
  }
  return (
    <Card className={TABLE.card}>
      <TableFrame label={t(`reports.kind.${report.lloji}`)}>
      <table className={`${TABLE.table} min-w-[980px]`} data-testid="tabela-javore">
        <thead className={TABLE.head}>
          <tr className="bg-sidebar/5 text-caption font-semibold text-ink-2">
            {['nr', 'data', ...CELLS, 'emri_inspektorit'].map((column) => (
              <th key={column} className="px-3 py-2.5 align-bottom" data-column={column}>
                {t(`reports.columns.${column}`)}
              </th>
            ))}
            {editable && <th className="px-2 py-2.5" aria-hidden="true" />}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id} data-testid="rresht" data-id={row.id} data-nr={row.nr} data-manual={row.manual} className="align-top">
              <td className="num px-3 py-2 text-meta font-semibold text-ink">{row.nr}</td>
              <td className="date px-3 py-2 text-meta text-ink" data-cell="data">
                {shortDate(row.data)}
                {row.manual && <span className="block text-caption text-ink-2">{t('reports.manualRow')}</span>}
              </td>
              {CELLS.map((cell) => {
                const mark = cellMark(row, cell)
                return (
                  <td key={cell} className="px-1.5 py-1.5" data-cell={cell} data-mark={mark}>
                    <EditableText
                      value={row[cell]}
                      editable={editable}
                      rows={3}
                      onSave={(value) => onSaveRow(row.id, { [cell]: value })}
                      aria-label={`${t(`reports.columns.${cell}`)} · ${row.nr}`}
                      title={mark === 'suggested' ? t('reports.suggested') : mark === 'edited' ? t('reports.editedByYou') : undefined}
                      className={`min-h-[74px] px-2 py-1.5 text-meta ${CELL_TINT[mark]}`}
                    />
                  </td>
                )
              })}
              <td className="px-3 py-2 text-meta text-ink" data-cell="emri_inspektorit">{row.emri_inspektorit}</td>
              {editable && (
                <td className="px-1 py-2">
                  {row.manual && (
                    <IconButton label={t('reports.deleteRow')} onClick={() => onDelete(row)} data-testid="fshij-rresht">
                      <Trash2 size={15} aria-hidden="true" />
                    </IconButton>
                  )}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
      </TableFrame>
      {editable && (
        <p className="flex items-center gap-2 px-4 py-2.5 text-caption text-ink-2">
          <span className="inline-block h-3 w-3 rounded-sm border border-warning/40 bg-warning-bg" aria-hidden="true" />
          {t('reports.suggested')}
        </p>
      )}
    </Card>
  )
}

function AddActivity({ report, busy, onAdd }) {
  const { t } = useTranslation()
  const first = report.periudha_nga
  const last = addDaysIso(first, 6) // Saturday and Sunday belong to the week too
  const [form, setForm] = useState({ data: first, aktiviteti_lloji: 'inspektim', aktiviteti: '', subjekti_vendi: '', veprimi: '', hapi_pasues: '' })
  const [adminDay, setAdminDay] = useState(first)
  const set = (part) => setForm((current) => ({ ...current, ...part }))

  async function submit(event) {
    event.preventDefault()
    const ok = await onAdd(form)
    if (ok) setForm((current) => ({ ...current, aktiviteti: '', subjekti_vendi: '', veprimi: '', hapi_pasues: '' }))
  }

  return (
    <Card data-testid="shto-aktivitet">
      <h2 className="text-card-title font-bold text-ink">{t('reports.addActivity')}</h2>
      <form onSubmit={submit} className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <Field label={t('reports.date')} htmlFor="akt-data">
          <Input id="akt-data" type="date" min={first} max={last} value={form.data} onChange={(event) => set({ data: event.target.value })} required />
        </Field>
        <Field label={t('reports.activityType')} htmlFor="akt-lloji">
          <Select id="akt-lloji" value={form.aktiviteti_lloji} onChange={(event) => set({ aktiviteti_lloji: event.target.value })}>
            {MANUAL_TYPES.map((type) => (
              <option key={type} value={type}>
                {t(`reports.types.${type}`)}
              </option>
            ))}
          </Select>
        </Field>
        {form.aktiviteti_lloji === 'tjeter' && (
          <Field label={t('reports.otherText')} htmlFor="akt-tjeter" required>
            <Input id="akt-tjeter" value={form.aktiviteti} maxLength={1000} onChange={(event) => set({ aktiviteti: event.target.value })} required />
          </Field>
        )}
        <Field label={t('reports.columns.subjekti_vendi')} htmlFor="akt-subjekti" optional>
          <Input id="akt-subjekti" value={form.subjekti_vendi} maxLength={1000} onChange={(event) => set({ subjekti_vendi: event.target.value })} />
        </Field>
        <Field label={t('reports.columns.veprimi')} htmlFor="akt-veprimi" optional>
          <Textarea id="akt-veprimi" rows={2} className="h-auto" value={form.veprimi} maxLength={1000} onChange={(event) => set({ veprimi: event.target.value })} />
        </Field>
        <Field label={t('reports.columns.hapi_pasues')} htmlFor="akt-hapi" optional>
          <Textarea id="akt-hapi" rows={2} className="h-auto" value={form.hapi_pasues} maxLength={1000} onChange={(event) => set({ hapi_pasues: event.target.value })} />
        </Field>
        <div className="md:col-span-2">
          <Button type="submit" disabled={busy} data-testid="shto-aktivitet-ruaj">
            <Plus size={16} aria-hidden="true" />
            {t('reports.add')}
          </Button>
        </div>
      </form>
      <div className="flex flex-wrap items-end gap-3 border-t border-line pt-3.5">
        <Field label={t('reports.adminWorkOn')} htmlFor="admin-data">
          <Input id="admin-data" type="date" min={first} max={last} value={adminDay} onChange={(event) => setAdminDay(event.target.value)} />
        </Field>
        <Button variant="soft" disabled={busy || !adminDay} onClick={() => onAdd({ data: adminDay, aktiviteti_lloji: 'administrative' })} data-testid="pune-administrative">
          <Plus size={16} aria-hidden="true" />
          {t('reports.adminWork')}
        </Button>
      </div>
    </Card>
  )
}

function FiguresTable({ rows, headers, testid, label }) {
  const { t } = useTranslation()
  return (
    <ScrollX label={label}>
      <table className={`${TABLE.table} min-w-[640px] text-meta`} data-testid={testid}>
        <thead>
          <tr className="bg-sidebar/5 text-caption font-semibold text-ink-2">
            <th className="px-3 py-2" />
            {headers.map((header, index) => (
              <th key={index} className="num px-2 py-2">
                {header}
              </th>
            ))}
            <th className="num px-2 py-2">{t('reports.total')}</th>
          </tr>
        </thead>
        <tbody>
          {figureTableRows(rows).map(({ kind, key, code, row }) =>
            kind === 'group' ? (
              <tr key={key}>
                <th colSpan={headers.length + 2} className="bg-page px-3 py-1.5 text-caption font-semibold text-ink">
                  {t(`reports.groups.${code}`)}
                </th>
              </tr>
            ) : (
              <tr key={key} data-kodi={row.kodi}>
                <td className="px-3 py-1.5 text-ink">{figureLabel(t, row)}</td>
                {row.vlerat.map((value, index) => (
                  <td key={index} className={`num px-2 py-1.5 ${value ? 'text-ink' : 'text-ink-2'}`}>
                    {value}
                  </td>
                ))}
                <td className="num px-2 py-1.5 font-semibold text-ink" data-testid="gjithsej">
                  {row.gjithsej}
                </td>
              </tr>
            ),
          )}
        </tbody>
      </table>
    </ScrollX>
  )
}

function PeriodSections({ report, editable, onSave }) {
  const { t } = useTranslation()
  const months = t('reports.monthsShort', { returnObjects: true })
  const figures = report.shifrat ?? { muajt: [], rreshtat: [] }
  const perInspector = figures.sipas_inspektorit
  const missing = missingByInspector(report.mungojne)
  const saveActivity = (index, text) =>
    onSave({ aktivitetet: report.aktivitetet.map((item, i) => ({ grupi: item.grupi, teksti: i === index ? text : item.teksti })) })

  return (
    <>
      {missing.length > 0 && (
        <div data-testid="mungojne">
          <Alert tone="amber">
            <span className="font-semibold">{t('reports.missing')}</span>{' '}
            {missing
              .map((person) => {
                const weeks = person.weeks.map((w) => t('reports.missingWeek', { from: shortDate(w.nga), to: shortDate(w.deri) })).join(', ')
                return report.konsoliduar ? `${person.name}: ${weeks}` : weeks
              })
              .join('; ')}
          </Alert>
        </div>
      )}

      <Card>
        {/* STEP 42: the section's title names its text box (axe: a form field without a label) */}
        <h2 id="raport-permbledhja-titulli" className="text-card-title font-bold text-ink">
          {t('reports.sections.summary')}
        </h2>
        <EditableText
          id="raport-permbledhja"
          aria-labelledby="raport-permbledhja-titulli"
          value={report.permbledhja}
          editable={editable}
          onSave={(value) => onSave({ permbledhja: value })}
          rows={5}
        />
      </Card>

      <Card>
        <div className="flex flex-col gap-0.5">
          <h2 className="text-card-title font-bold text-ink">{t('reports.sections.numbers')}</h2>
          <p className="text-meta text-ink-2">{t('reports.numbersNote')}</p>
        </div>
        <FiguresTable rows={figures.rreshtat} headers={figures.muajt.map((m) => months[m.muaji - 1])} testid="pasqyra" label={t('reports.sections.numbers')} />
        {perInspector && (
          <>
            <div className="flex flex-col gap-0.5 pt-2">
              <h3 className="text-body font-bold text-ink">{t('reports.perInspector')}</h3>
              <p className="text-meta text-ink-2">{t('reports.perInspectorNote')}</p>
            </div>
            <FiguresTable rows={perInspector.rreshtat} headers={perInspector.inspektoret.map((i) => i.emri)} testid="pasqyra-inspektoret" label={t('reports.perInspector')} />
          </>
        )}
      </Card>

      <Card>
        <h2 className="text-card-title font-bold text-ink">{t('reports.sections.activities')}</h2>
        {report.aktivitetet.length === 0 && <p className="text-meta text-ink-2">{t('reports.noActivities')}</p>}
        {report.aktivitetet.map((item, index) => (
          <Field key={item.grupi} label={item.grupi} htmlFor={`aktivitet-${index}`}>
            <EditableText id={`aktivitet-${index}`} value={item.teksti} editable={editable} onSave={(text) => saveActivity(index, text)} rows={4} data-grupi={item.grupi} />
          </Field>
        ))}
      </Card>

      <Card>
        <h2 id="raport-sfidat-titulli" className="text-card-title font-bold text-ink">
          {t('reports.sections.challenges')}
        </h2>
        <EditableText
          id="raport-sfidat"
          aria-labelledby="raport-sfidat-titulli"
          value={report.sfidat}
          editable={editable}
          onSave={(value) => onSave({ sfidat: value })}
          rows={4}
        />
      </Card>
    </>
  )
}
