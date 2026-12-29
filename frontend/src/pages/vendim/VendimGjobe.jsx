import { AlertTriangle, ArrowLeft, Ban, CheckCircle2, ChevronDown, Download, History, PanelRightOpen, PencilLine, Printer, RefreshCw, RotateCcw, Save, Sparkles, X } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, errorMessage } from '../../api/client'
import { useToast } from '../../components/Toast'
import { Alert, Button, ConfirmDialog, Field, IconButton, Input, Loading, Pill, ReasonDialog, Select, Textarea } from '../../components/ui'
import { useAuth } from '../../auth/useAuth'
import { useBack } from '../../nav/back'
import { downloadFile } from '../../utils/download'
import { dateTime } from '../../utils/date'
import {
  AUTOSAVE_DELAY_MS,
  PARTY_BY_SCENARIO,
  STATUS_TONE,
  VEHICLE_FIELDS,
  changedLabel,
  changedPaths,
  hasVehicle,
  isRequired,
  isSuggested,
  localDay,
  fieldTarget,
  opensRegister,
  patchBody,
  pdfName,
  previewOf,
  rangesOf,
  reconcile,
  setPath,
  toForm,
} from './helpers'
import { SCENARIOS, TEXT_BLOCKS, amountAllowed, buildDocument, copiesNote, docDate, missingFields, rangeText } from './tekst'
import VendimDokument from './VendimDokument'

/* "Vendim për ndëshkim me gjobë" (STEP 35, redesigned in STEP 37): ONE full-screen view of the decision —
   the document itself, centred like a paper page, exactly as it prints. One fixed action bar on top (back,
   status, save state, the missing fields, Ruaj, Lësho, Printo, Shkarko PDF, Mbyll). Clicking a value on the
   document opens its field in a side drawer that can be closed (Esc / ×); the missing fields are listed and
   each jumps to its field. Autosaved; what the system / AI filled is marked until edited. "Lësho vendimin"
   numbers and locks it; then delivered / paid / appeals (the drawer's "Ndjekja"), the director annuls. */

const LONG_FIELDS = new Set(['urdhresa'])

function Mark({ show, ai }) {
  const { t } = useTranslation()
  if (!show) return null
  return (
    <span className="inline-flex items-center gap-1 text-caption font-semibold text-primary" data-testid="sugjeruar">
      <Sparkles size={13} aria-hidden="true" />
      {ai ? t('fineDecision.aiSuggested') : t('fineDecision.systemSuggested')}
    </span>
  )
}

function Section({ title, children, testid }) {
  return (
    <section className="flex flex-col gap-3 border-b border-line px-5 py-4 last:border-b-0" data-testid={testid}>
      <h2 className="text-card-title font-bold text-ink">{title}</h2>
      {children}
    </section>
  )
}

/** "N fusha mungojnë ▾": the list of the missing fields; each jumps to its field in the drawer. */
function MissingMenu({ gaps, label, onPick }) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const box = useRef(null)
  useEffect(() => {
    if (!open) return undefined
    const close = (event) => !box.current?.contains(event.target) && setOpen(false)
    const escape = (event) => event.key === 'Escape' && (event.stopPropagation(), setOpen(false))
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', escape, true)
    return () => {
      document.removeEventListener('mousedown', close)
      document.removeEventListener('keydown', escape, true)
    }
  }, [open])
  if (!gaps.length) {
    return (
      <span className="inline-flex items-center gap-1 text-meta font-semibold text-success" data-testid="mungojne" data-count={0}>
        <CheckCircle2 size={15} aria-hidden="true" />
        <span className="hidden lg:inline">{t('fineDecision.complete')}</span>
      </span>
    )
  }
  return (
    <div className="relative" ref={box}>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-haspopup="true"
        className="inline-flex items-center gap-1.5 rounded-sm border border-danger/40 bg-danger-bg px-3 py-[7px] text-meta font-semibold text-danger hover:border-danger"
        data-testid="mungojne"
        data-count={gaps.length}
      >
        <AlertTriangle size={14} aria-hidden="true" />
        <span className="hidden sm:inline">{t('fineDecision.missing', { count: gaps.length })}</span>
        <span className="sm:hidden" aria-label={t('fineDecision.missing', { count: gaps.length })}>{gaps.length}</span>
        <ChevronDown size={14} aria-hidden="true" />
      </button>
      {open && (
        <div className="absolute top-full right-0 z-40 mt-1.5 w-[300px] max-w-[calc(100vw-24px)] rounded-card border border-line bg-surface py-2 shadow-xl" data-testid="mungojne-lista">
          <p className="px-4 pb-1.5 text-caption font-semibold tracking-wide text-ink-2 uppercase">{t('fineDecision.view.missingTitle')}</p>
          <ul className="max-h-[50vh] overflow-auto">
            {gaps.map((path) => (
              <li key={path}>
                <button
                  type="button"
                  className="flex w-full items-center gap-2 px-4 py-2 text-left text-meta text-ink hover:bg-sunken focus-visible:bg-sunken"
                  onClick={() => {
                    setOpen(false)
                    onPick(path)
                  }}
                  data-testid={`mungon-${path}`}
                >
                  <span className="size-1.5 shrink-0 rounded-full bg-danger" aria-hidden="true" />
                  {label(path)}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

/** A bar button: icon + label (the label hidden on narrow screens, then the tooltip and aria-label say it). */
function BarButton({ icon: Icon, label, hint, testid, ...props }) {
  return (
    <span title={hint ?? label} className="inline-flex">
      <Button size="sm" aria-label={label} data-testid={testid} className="!px-2 sm:!px-3" {...props}>
        <Icon size={15} aria-hidden="true" />
        <span className="hidden xl:inline">{label}</span>
      </Button>
    </span>
  )
}

function SaveState({ state }) {
  const { t } = useTranslation()
  const text = { idle: '', dirty: t('procesverbal.unsaved'), saving: t('procesverbal.saving'), saved: t('fineDecision.saved'), error: t('procesverbal.saveError') }[state]
  const tone = state === 'error' ? 'text-danger' : state === 'saved' ? 'text-success' : 'text-ink-2'
  return (
    <span className={`text-meta font-medium ${tone}`} data-testid="autosave" data-state={state} aria-live="polite">
      {text}
    </span>
  )
}

/** The versions of a corrected decision (STEP 39): who, when, why, what changed; each one viewable on the
    page and as a PDF (an older one stamped as replaced). */
function Versions({ v, viewing, onView, onError }) {
  const { t } = useTranslation()
  const [rows, setRows] = useState(null)
  useEffect(() => {
    let alive = true
    api
      .get(`/vendim-gjobe/${v.id}/versionet`)
      .then(({ data }) => alive && setRows(data))
      .catch((err) => alive && onError(errorMessage(err)))
    return () => {
      alive = false
    }
  }, [v.id, v.versioni, onError])
  if (!rows?.length) return null
  const name = (person) => (person ? `${person.emri} ${person.mbiemri}` : '—')
  return (
    <Section title={t('fineDecision.versions.title')} testid="versionet">
      <ol className="flex flex-col gap-2.5">
        {[...rows].reverse().map((row) => (
          <li key={row.versioni} className={`flex flex-col gap-1 rounded-item border px-3 py-2.5 ${viewing === row.versioni ? 'border-primary bg-primary-tint/40' : 'border-line'}`} data-testid="versioni-rresht" data-versioni={row.versioni}>
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-meta font-bold text-ink">{t('fineDecision.versions.pill', { n: row.versioni })}</span>
              {row.aktual && <Pill tone="green">{t('fineDecision.versions.current')}</Pill>}
              {row.versioni === 1 && <Pill tone="neutral">{t('fineDecision.versions.issuedAs')}</Pill>}
              <div className="flex-1" />
              <Button size="sm" variant="secondary" onClick={() => onView(row)} disabled={viewing === row.versioni} data-testid="shiko-versionin">
                {t('fineDecision.versions.view')}
              </Button>
              <Button
                size="sm"
                variant="secondary"
                onClick={() => downloadFile(`/vendim-gjobe/${v.id}/versionet/${row.versioni}/pdf`, pdfName(v).replace(/(-anuluar)?\.pdf$/, `-v${row.versioni}.pdf`)).catch((err) => onError(errorMessage(err)))}
                data-testid="pdf-versionit"
              >
                <Download size={14} aria-hidden="true" /> {t('fineDecision.versions.pdf')}
              </Button>
            </div>
            <span className="text-caption text-ink-2">{t('fineDecision.versions.by', { name: name(row.ndryshuar_nga), date: dateTime(row.ndryshuar_at) })}</span>
            {row.arsyeja && <span className="text-meta text-ink" data-testid="versioni-arsyeja">{t('fineDecision.versions.reason', { reason: row.arsyeja })}</span>}
            {row.fushat.length > 0 && (
              <span className="text-caption text-ink-2" data-testid="versioni-fushat">
                {t('fineDecision.versions.changed', { fields: row.fushat.map((path) => changedLabel(t, path)).join(', ') })}
              </span>
            )}
          </li>
        ))}
      </ol>
    </Section>
  )
}

function FollowUp({ v, role, onSaved, onError }) {
  const { t } = useTranslation()
  const today = localDay()
  const [delivered, setDelivered] = useState(v.dorezuar_data ?? today)
  const [paidOn, setPaidOn] = useState(v.paguar_data ?? today)
  const [paidAmount, setPaidAmount] = useState(v.paguar_shuma ? String(Number(v.paguar_shuma)) : String(v.shuma ?? ''))
  const [number, setNumber] = useState('')
  const [busy, setBusy] = useState(false)

  async function post(path, body, message) {
    setBusy(true)
    try {
      const { data } = await api.post(`/vendim-gjobe/${v.id}/${path}`, body)
      onSaved(data, message)
    } catch (err) {
      onError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const canAct = v.mund_ta_ndjeke
  return (
    <Section title={t('fineDecision.followUp.title')} testid="ndjekja">
      {v.numri_manual && !v.numri_rendor && canAct && (
        <div className="flex flex-wrap items-end gap-2" data-testid="numri-manual">
          <Field label={t('fineDecision.followUp.number')} htmlFor="vg-numri" hint={t('fineDecision.followUp.numberHint')}>
            <Input id="vg-numri" type="number" min="1" value={number} onChange={(e) => setNumber(e.target.value)} className="w-[160px]" />
          </Field>
          <Button size="sm" disabled={busy || !number} onClick={() => post('numri', { numri: Number(number) }, t('fineDecision.followUp.numberSaved'))} data-testid="ruaj-numrin">
            {t('common.save')}
          </Button>
        </div>
      )}
      <div className="flex flex-wrap items-end gap-2">
        <Field label={t('fineDecision.followUp.delivered')} htmlFor="vg-dorezuar">
          <Input id="vg-dorezuar" type="date" value={delivered} max={today} onChange={(e) => setDelivered(e.target.value)} disabled={!canAct} className="w-[180px]" />
        </Field>
        {canAct && (
          <Button size="sm" variant="secondary" disabled={busy || !delivered} onClick={() => post('dorezimi', { data: delivered }, t('fineDecision.followUp.deliveredSaved'))} data-testid="ruaj-dorezimin">
            {t('common.save')}
          </Button>
        )}
      </div>
      {v.dorezuar_data ? (
        <dl className="grid grid-cols-2 gap-2 text-meta" data-testid="afatet-vendimit">
          <div>
            <dt className="text-ink-2">{t('fineDecision.followUp.appealUntil', { count: v.shablloni.dite_ankese })}</dt>
            <dd className="font-semibold text-ink" data-testid="afati-ankeses">{docDate(v.afati_ankeses)}</dd>
          </div>
          <div>
            <dt className="text-ink-2">{t('fineDecision.followUp.payUntil', { count: v.shablloni.dite_pagese })}</dt>
            <dd className="font-semibold text-ink" data-testid="afati-pageses">{docDate(v.afati_pageses)}</dd>
          </div>
        </dl>
      ) : (
        <p className="text-caption text-ink-2">{t('fineDecision.followUp.deliveredHint')}</p>
      )}
      <div className="flex flex-wrap items-end gap-2 border-t border-line pt-3">
        <Field label={t('fineDecision.followUp.paidOn')} htmlFor="vg-paguar">
          <Input id="vg-paguar" type="date" value={paidOn} max={today} onChange={(e) => setPaidOn(e.target.value)} disabled={!canAct} className="w-[180px]" />
        </Field>
        <Field label={t('fineDecision.followUp.paidAmount')} htmlFor="vg-shuma-paguar">
          <Input id="vg-shuma-paguar" type="number" min="0" step="0.01" value={paidAmount} onChange={(e) => setPaidAmount(e.target.value)} disabled={!canAct} className="w-[140px]" />
        </Field>
        {canAct && (
          <Button size="sm" variant="secondary" disabled={busy || !paidOn || !paidAmount} onClick={() => post('pagesa', { data: paidOn, shuma: paidAmount }, t('fineDecision.followUp.paidSaved'))} data-testid="ruaj-pagesen">
            {t('fineDecision.followUp.markPaid')}
          </Button>
        )}
      </div>
      {v.paguar_data && (
        <p className="text-meta text-ink" data-testid="pagesa">
          {t('fineDecision.followUp.paid', { amount: Number(v.paguar_shuma), date: docDate(v.paguar_data) })}{' '}
          {v.paguar_50 && <Pill tone="green">{t('fineDecision.followUp.half')}</Pill>}
        </p>
      )}
      <div className="flex flex-col gap-1.5 border-t border-line pt-3" data-testid="ankesat">
        <span className="text-meta font-semibold text-ink">{t('fineDecision.followUp.appeals')}</span>
        {v.ankesat.length === 0 && <span className="text-caption text-ink-2">{t('fineDecision.followUp.noAppeals')}</span>}
        {v.ankesat.map((a) => (
          <span key={a.id} className="text-meta text-ink">
            {a.numri_protokollit ?? `#${a.id}`} · {t(`fineDecision.appealStatus.${a.statusi}`)}
          </span>
        ))}
        {/* the appeals live in the case register (the director's and the admin's) */}
        {v.ankesat.length > 0 && opensRegister(role) && (
          <Link to="/evidenca" className="text-meta font-semibold text-primary">
            {t('fineDecision.followUp.openRegister')}
          </Link>
        )}
      </div>
    </Section>
  )
}

/** STEP 42: the director's view (/drejtor/vendimet/:id) is read-only whatever the server says: view, print, download. */
const READ_ONLY = { mund_ta_ndryshoje: false, mund_ta_ndjeke: false, mund_ta_korrigjoje: false, mund_ta_anuloje: false }

export default function VendimGjobe({ readOnly = false }) {
  const { t } = useTranslation()
  const { id } = useParams()
  const { user } = useAuth()
  const toast = useToast()
  const navigate = useNavigate()
  const [v, setV] = useState(null)
  const [form, setForm] = useState(null)
  const [error, setError] = useState('')
  const [saveState, setSaveState] = useState('idle')
  const [busy, setBusy] = useState(false)
  const [downloading, setDownloading] = useState(false)
  const [issuing, setIssuing] = useState(false)
  const [annulling, setAnnulling] = useState(false)
  // STEP 39: "Korrigjo vendimin" (an issued decision edited here, saved once with a reason) and a version shown
  const [correcting, setCorrecting] = useState(false)
  const [askReason, setAskReason] = useState(false)
  const [viewing, setViewing] = useState(null)
  const [drawer, setDrawer] = useState(false)
  const [target, setTarget] = useState(null)
  const pending = useRef(new Set())
  const formRef = useRef(null)
  const timer = useRef(null)
  const saving = useRef(Promise.resolve())
  const drawerRef = useRef(null)
  const opened = useRef(false)
  const correctingRef = useRef(false)
  useEffect(() => {
    correctingRef.current = correcting
  }, [correcting])
  // STEP 40: back to the list the decision belongs to (the director's finished decisions), else its procesverbal
  const parent = { admin: '/vendimet-gjobe', drejtor: '/drejtor/vendimet' }[user.role] ?? (v ? `/procesverbal/${v.procesverbal_id}` : '/inspektor/vendimet')
  const back = useBack(parent)

  useEffect(() => {
    api
      .get(`/vendim-gjobe/${id}`)
      .then(({ data }) => {
        setV(readOnly ? { ...data, ...READ_ONLY } : data)
        setForm(toForm(data))
        // an editable draft opens with its fields at hand (on a wide screen); the document alone otherwise
        if (!opened.current) {
          opened.current = true
          setDrawer(Boolean(data.mund_ta_ndryshoje) && window.matchMedia('(min-width: 1024px)').matches)
        }
      })
      .catch((err) => setError(errorMessage(err)))
    return () => clearTimeout(timer.current)
  }, [id, readOnly])

  useEffect(() => {
    formRef.current = form
  }, [form])

  const ranges = useMemo(() => rangesOf(v, form), [v, form])
  const vRef = useRef(null)
  useEffect(() => {
    vRef.current = v
  }, [v])

  // A colleague issued (or annulled) the draft meanwhile: show the decision as it is now, locked.
  const lockedElsewhere = useCallback(async (err) => {
    if (err.response?.status !== 409 || err.response?.data?.code !== 'vendim_not_draft') return false
    pending.current = new Set()
    clearTimeout(timer.current)
    try {
      const { data } = await api.get(`/vendim-gjobe/${id}`)
      setV(readOnly ? { ...data, ...READ_ONLY } : data)
      setForm(toForm(data))
    } catch {
      // the message already shown says why nothing was saved
    }
    return true
  }, [id, readOnly])

  const flush = useCallback(() => {
    clearTimeout(timer.current)
    saving.current = saving.current.then(async () => {
      const paths = [...pending.current]
      const current = formRef.current
      if (!paths.length || !current) return
      const body = patchBody(current, paths, rangesOf(vRef.current, current), vRef.current.tekste_standarde)
      pending.current = new Set()
      if (!Object.keys(body).length) {
        setSaveState('idle')
        return
      }
      setSaveState('saving')
      try {
        const { data } = await api.patch(`/vendim-gjobe/${id}`, body)
        setV(readOnly ? { ...data, ...READ_ONLY } : data)
        setForm((latest) => reconcile(latest, data, [...pending.current]))
        setSaveState(pending.current.size ? 'dirty' : 'saved')
      } catch (err) {
        setError(errorMessage(err))
        setSaveState((await lockedElsewhere(err)) ? 'idle' : 'error')
      }
    })
    return saving.current
  }, [id, lockedElsewhere, readOnly])

  // leaving (a link, the back button, closing the tab) never loses the last keystrokes
  useEffect(() => {
    const warn = (event) => {
      if (!pending.current.size) return
      flush()
      event.preventDefault()
      event.returnValue = ''
    }
    window.addEventListener('beforeunload', warn)
    return () => {
      window.removeEventListener('beforeunload', warn)
      if (pending.current.size) flush()
    }
  }, [flush])

  // Esc closes the drawer (not while a dialog is open: the dialog closes first)
  useEffect(() => {
    if (!drawer || issuing || annulling || askReason) return undefined
    const escape = (event) => {
      if (event.key === 'Escape' && !event.defaultPrevented) setDrawer(false)
    }
    document.addEventListener('keydown', escape)
    return () => document.removeEventListener('keydown', escape)
  }, [drawer, issuing, annulling, askReason])

  // a click on the document / a missing field: open the drawer at that field and focus it
  useEffect(() => {
    if (!target || !drawer) return undefined
    const frame = requestAnimationFrame(() => {
      const { input, section } = fieldTarget(target)
      const element = document.getElementById(input) ?? (section && drawerRef.current?.querySelector(`[data-testid=${section}]`))
      setTarget(null)
      if (!element) return
      element.scrollIntoView({ block: 'center' })
      if (typeof element.focus === 'function' && element.matches('input, select, textarea')) element.focus({ preventScroll: true })
      element.classList.remove('vg-flash')
      void element.offsetWidth // restart the highlight
      element.classList.add('vg-flash')
    })
    return () => cancelAnimationFrame(frame)
  }, [target, drawer])

  function jumpTo(path) {
    setDrawer(true)
    setTarget(path)
  }

  function change(path, value) {
    setForm((current) => setPath(current, path, value))
    if (correctingRef.current) return // a correction is saved once, with its reason ("Ruaj korrigjimin")
    pending.current.add(path)
    setSaveState('dirty')
    clearTimeout(timer.current)
    timer.current = setTimeout(flush, AUTOSAVE_DELAY_MS)
  }

  const onInput = (path) => (event) => change(path, event.target.type === 'checkbox' ? event.target.checked : event.target.value)

  async function action(run, message) {
    setBusy(true)
    setError('')
    try {
      await flush()
      const { data } = await run()
      setV(readOnly ? { ...data, ...READ_ONLY } : data)
      setForm(toForm(data))
      if (message) toast(message)
      return data
    } catch (err) {
      setError(errorMessage(err))
      await lockedElsewhere(err)
      return null
    } finally {
      setBusy(false)
    }
  }

  async function save() {
    await flush()
    if (!pending.current.size) toast(t('fineDecision.view.savedToast'))
  }

  function startCorrecting() {
    setViewing(null)
    setForm(toForm(v))
    setCorrecting(true)
    setDrawer(true)
  }

  function stopCorrecting() {
    setCorrecting(false)
    setForm(toForm(v))
  }

  async function saveCorrection(reason) {
    const paths = changedPaths(v, form)
    if (!paths.length) {
      setAskReason(false)
      setError(t('fineDecision.correction.nothing'))
      return
    }
    const body = patchBody(form, paths, ranges, v.tekste_standarde)
    const data = await action(() => api.post(`/vendim-gjobe/${id}/korrigjo`, { arsyeja: reason, ndryshimet: body }), null)
    if (data) {
      setAskReason(false)
      setCorrecting(false)
      toast(t('fineDecision.correction.saved', { n: data.versioni }))
    }
  }

  async function viewVersion(row) {
    if (row.aktual) {
      setViewing(null)
      return
    }
    try {
      const { data } = await api.get(`/vendim-gjobe/${id}/versionet/${row.versioni}`)
      setViewing(data)
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  async function downloadPdf() {
    setDownloading(true)
    setError('')
    try {
      await flush()
      await downloadFile(`/vendim-gjobe/${id}/pdf`, pdfName(vRef.current))
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setDownloading(false)
    }
  }

  async function leave(go) {
    await flush()
    go()
  }

  if (!v || !form) {
    return (
      <div className="flex min-h-dvh flex-col bg-page">
        <div className="flex h-14 items-center gap-2 border-b border-line bg-surface px-3">
          <IconButton label={t('nav.back')} onClick={back} data-testid="kthehu">
            <ArrowLeft size={18} aria-hidden="true" />
          </IconButton>
          <h1 className="text-body font-bold text-ink">{t('fineDecision.title')}</h1>
        </div>
        <main className="mx-auto w-full max-w-[816px] p-6">{error ? <Alert>{error}</Alert> : <Loading />}</main>
      </div>
    )
  }

  const draftEditable = v.mund_ta_ndryshoje
  const editable = draftEditable || correcting
  const preview = previewOf(v, form, ranges)
  const blocks = viewing ? buildDocument(viewing.te_dhenat, viewing.te_dhenat.shablloni) : buildDocument(preview, v.shablloni)
  const corrections = correcting ? changedPaths(v, form) : []
  const standardTexts = v.tekste_standarde ?? {}
  const gaps = editable ? missingFields(preview) : []
  const invalid = (path) => editable && gaps.includes(path)
  const amountError = form.shuma !== '' && !amountAllowed(form.shuma, ranges)
  const article = v.nenet.find((n) => n.nr === Number(form.nr_katalogut))
  const penalOptions = article?.opsionet ?? []
  const label = (path) => t(`fineDecision.fields.${path}`)
  const missingLabel = (path) => (path === 'arsyetimi' ? t('fineDecision.sections.reasoning') : label(path))
  const text = (path, { area = false, type = 'text', required = false, max } = {}) => (
    <Field key={path} label={label(path)} htmlFor={`vg-${path}`} required={editable && required} error={invalid(path) ? t('fineDecision.required') : undefined}>
      <Mark show={isSuggested(v, form, path)} />
      {area ? (
        <Textarea id={`vg-${path}`} value={path.split('.').reduce((o, k) => o?.[k], form) ?? ''} onChange={onInput(path)} disabled={!editable} invalid={invalid(path)} maxLength={max ?? 2000} className="h-[90px]" />
      ) : (
        <Input id={`vg-${path}`} type={type} value={path.split('.').reduce((o, k) => o?.[k], form) ?? ''} onChange={onInput(path)} disabled={!editable} invalid={invalid(path)} maxLength={max ?? 160} />
      )}
    </Field>
  )
  const scenario = form.skenari
  const title = v.numri ? t('fineDecision.titleWithNumber', { numri: v.numri }) : t('fineDecision.title')
  const issued = v.statusi === 'leshuar'
  const drawerTitle = v.statusi === 'draft' ? t('fineDecision.view.drawerTitle') : t('fineDecision.view.followUp')

  return (
    <div className="flex h-dvh flex-col overflow-hidden bg-page print:h-auto print:overflow-visible" data-testid="vendim-pamja">
      <header className="z-20 flex shrink-0 flex-wrap items-center gap-x-2 gap-y-1.5 border-b border-line bg-surface px-3 py-2 print:hidden" data-testid="vendim-toolbar">
        <IconButton label={t('nav.back')} onClick={() => leave(back)} data-testid="kthehu">
          <ArrowLeft size={18} aria-hidden="true" />
        </IconButton>
        <div className="flex min-w-0 flex-1 items-center gap-2.5">
          <div className="min-w-0">
            <h1 className="truncate text-body font-bold text-ink" data-testid="vendim-titulli">
              {title}
            </h1>
            <p className="hidden truncate text-caption text-ink-2 sm:block">
              {user.role === 'admin' ? (
                t('fineDecision.subtitle', { serial: v.procesverbali.numri_serik, numri: v.numri_gjurmimit })
              ) : (
                <Link to={`/procesverbal/${v.procesverbal_id}`} className="hover:text-primary hover:underline" onClick={() => flush()}>
                  {t('fineDecision.subtitle', { serial: v.procesverbali.numri_serik, numri: v.numri_gjurmimit })}
                </Link>
              )}
            </p>
          </div>
          <span data-testid="vendim-statusi" data-status={v.statusi}>
            <Pill tone={STATUS_TONE[v.statusi]}>{t(`fineDecision.status.${v.statusi}`)}</Pill>
          </span>
          {draftEditable && <SaveState state={saveState} />}
          {v.versioni > 1 && (
            <span data-testid="versioni" data-versioni={v.versioni}>
              <Pill tone="teal">{t('fineDecision.versions.pill', { n: v.versioni })}</Pill>
            </span>
          )}
        </div>
        {/* a phone: the actions get the second row to themselves, × stays next to the title */}
        <div className="flex min-w-0 flex-wrap items-center justify-end gap-1 max-sm:order-last max-sm:w-full sm:gap-1.5">
          {editable && <MissingMenu gaps={gaps} label={missingLabel} onPick={jumpTo} />}
          <BarButton
            icon={PanelRightOpen}
            variant={drawer ? 'soft' : 'secondary'}
            label={drawerTitle}
            onClick={() => setDrawer((open) => !open)}
            aria-expanded={drawer}
            aria-controls="vendim-sirtari"
            testid="hap-fushat"
          />
          {draftEditable && (
            <BarButton icon={Save} variant="secondary" label={t('fineDecision.view.save')} onClick={save} disabled={saveState === 'saving'} testid="ruaj" />
          )}
          {v.mund_ta_korrigjoje && !correcting && !viewing && (
            <BarButton icon={PencilLine} variant="secondary" label={t('fineDecision.correction.start')} onClick={startCorrecting} disabled={busy} testid="korrigjo" />
          )}
          {correcting && (
            <>
              <BarButton
                icon={Save}
                label={t('fineDecision.correction.save')}
                hint={corrections.length ? t('fineDecision.correction.unsaved', { count: corrections.length }) : t('fineDecision.correction.nothing')}
                onClick={() => setAskReason(true)}
                disabled={busy || !corrections.length || amountError || gaps.length > 0}
                testid="ruaj-korrigjimin"
              />
              <BarButton icon={RotateCcw} variant="secondary" label={t('fineDecision.correction.cancel')} onClick={stopCorrecting} disabled={busy} testid="anulo-korrigjimin" />
            </>
          )}
          {draftEditable && (
            <BarButton
              icon={CheckCircle2}
              label={t('fineDecision.issue')}
              hint={gaps.length ? t('fineDecision.missing', { count: gaps.length }) : t('fineDecision.issue')}
              onClick={() => setIssuing(true)}
              disabled={busy || gaps.length > 0 || amountError}
              testid="lesho"
            />
          )}
          <BarButton
            icon={Printer}
            variant="secondary"
            label={t('procesverbal.print')}
            hint={issued ? copiesNote(v.shablloni) : t('fineDecision.view.printAfterIssue')}
            onClick={() => leave(() => window.print())}
            disabled={!issued || correcting || Boolean(viewing)}
            testid="printo"
          />
          <BarButton
            icon={Download}
            variant="secondary"
            label={downloading ? t('fineDecision.view.downloading') : t('fineDecision.view.download')}
            hint={v.statusi === 'draft' ? t('fineDecision.view.draftPdf') : t('fineDecision.view.download')}
            onClick={downloadPdf}
            disabled={downloading}
            testid="shkarko-pdf"
          />
          {v.mund_ta_anuloje && (
            <BarButton icon={Ban} variant="destructive" label={t('fineDecision.annul')} onClick={() => setAnnulling(true)} disabled={busy} testid="anulo" />
          )}
          <IconButton label={t('common.close')} onClick={() => leave(() => navigate(parent))} align="end" data-testid="mbyll">
            <X size={18} aria-hidden="true" />
          </IconButton>
        </div>
      </header>

      <div className="flex min-h-0 flex-1">
        {/* focusable: the paper scrolls with the arrow keys too (axe: scrollable-region-focusable) */}
        <main tabIndex={0} aria-label={title} className="min-w-0 flex-1 overflow-auto bg-sunken px-3 py-5 focus-visible:outline-2 focus-visible:outline-primary sm:px-6" data-testid="vendim-kanavaca">
          <div className="mx-auto flex w-full max-w-[816px] flex-col gap-3 pb-4 print:hidden">
            {error && <Alert onClose={() => setError('')}>{error}</Alert>}
            {v.statusi === 'anuluar' && (
              <Alert tone="amber">
                {t('fineDecision.annulled', { name: v.anuluar_nga_person ? `${v.anuluar_nga_person.emri} ${v.anuluar_nga_person.mbiemri}` : '—', date: dateTime(v.anuluar_at) })}{' '}
                “{v.arsyeja_anulimit}”
              </Alert>
            )}
            {v.statusi === 'draft' && !editable && <Alert tone="teal">{t('fineDecision.readOnlyDraft')}</Alert>}
            {v.statusi !== 'draft' && v.leshuar_nga_person && (
              <p className="flex flex-wrap gap-x-3 text-meta text-ink-2">
                <span>{t('fineDecision.issuedBy', { name: `${v.leshuar_nga_person.emri} ${v.leshuar_nga_person.mbiemri}`, date: dateTime(v.leshuar_at) })}</span>
                {issued && <span data-testid="kopjet">{copiesNote(v.shablloni)}</span>}
              </p>
            )}
            {correcting && (
              <div data-testid="korrigjim-banner">
                <Alert tone="amber">
                  {t('fineDecision.correction.banner')}
                  {corrections.length > 0 && ` ${t('fineDecision.correction.unsaved', { count: corrections.length })}`}
                </Alert>
              </div>
            )}
            {viewing && (
              <div className="flex flex-wrap items-center gap-2 rounded-item bg-primary-tint px-4 py-3 text-meta text-ink" data-testid="po-shihet-versioni" data-versioni={viewing.versioni}>
                <History size={16} className="text-primary" aria-hidden="true" />
                <span className="flex-1">
                  {t('fineDecision.versions.viewing', {
                    n: viewing.versioni,
                    date: dateTime(viewing.ndryshuar_at),
                    name: viewing.ndryshuar_nga ? `${viewing.ndryshuar_nga.emri} ${viewing.ndryshuar_nga.mbiemri}` : '—',
                  })}
                </span>
                <Button size="sm" variant="secondary" onClick={() => setViewing(null)} data-testid="versioni-aktual">
                  {t('fineDecision.versions.backToCurrent')}
                </Button>
              </div>
            )}
            {editable && !viewing && <p className="text-caption text-ink-2">{t('fineDecision.view.clickHint')}</p>}
          </div>
          <div className="mx-auto w-full max-w-[816px]" data-testid="vendim-paraqitja">
            <VendimDokument blocks={blocks} printable={issued && !correcting && !viewing} editable={editable && !viewing} onField={jumpTo} />
          </div>
        </main>

        {drawer && (
          <aside
            id="vendim-sirtari"
            ref={drawerRef}
            aria-label={drawerTitle}
            className="fixed inset-0 z-30 flex flex-col bg-surface lg:static lg:z-auto lg:w-[420px] lg:shrink-0 lg:border-l lg:border-line print:hidden"
            data-testid="vendim-sirtari"
          >
            <div className="sticky top-0 z-10 flex h-14 shrink-0 items-center gap-2 border-b border-line bg-surface px-5">
              <h2 className="flex-1 truncate text-body font-bold text-ink">{drawerTitle}</h2>
              <IconButton label={t('fineDecision.view.closeDrawer')} onClick={() => setDrawer(false)} align="end" data-testid="mbyll-fushat">
                <X size={18} aria-hidden="true" />
              </IconButton>
            </div>
            <div className="vendim-editori min-h-0 flex-1 overflow-auto" data-testid="vendim-form">
              {v.statusi !== 'draft' && <Versions v={v} viewing={viewing?.versioni ?? null} onView={viewVersion} onError={setError} />}
              {v.statusi !== 'draft' && <FollowUp key={`${v.updated_at}-${v.statusi}`} v={v} role={user.role} onSaved={(data, message) => { setV(readOnly ? { ...data, ...READ_ONLY } : data); setForm(toForm(data)); toast(message) }} onError={setError} />}

              <Section title={t('fineDecision.sections.scenario')} testid="seksioni-skenari">
                <Field label={t('fineDecision.fields.skenari')} htmlFor="vg-skenari">
                  <Select id="vg-skenari" value={scenario} onChange={onInput('skenari')} disabled={!editable}>
                    {SCENARIOS.map((s) => (
                      <option key={s} value={s}>
                        {t(`fineDecision.scenarios.${s}`)}
                      </option>
                    ))}
                  </Select>
                </Field>
                <Field label={t('fineDecision.fields.fillimi')} htmlFor="vg-fillimi">
                  <Select id="vg-fillimi" value={form.fillimi} onChange={onInput('fillimi')} disabled={!editable}>
                    {['detyre_zyrtare', 'informacion_foto', 'urdhrese'].map((s) => (
                      <option key={s} value={s}>
                        {t(`fineDecision.start.${s}`)}
                      </option>
                    ))}
                  </Select>
                </Field>
              </Section>

              <Section title={t('fineDecision.sections.party')} testid="seksioni-pala">
                <p className="text-caption text-ink-2">{t('fineDecision.partyHint')}</p>
                <div className="grid gap-3 sm:grid-cols-2">
                  {PARTY_BY_SCENARIO[scenario].map((field) =>
                    text(`pala.${field}`, { area: LONG_FIELDS.has(field), required: isRequired(scenario, 'pala', field), max: field === 'urdhresa' ? 600 : field === 'nr_personal' ? 10 : 160 }),
                  )}
                </div>
              </Section>

              {hasVehicle(scenario) && (
                <Section title={t('fineDecision.sections.vehicle')} testid="seksioni-automjeti">
                  <div className="grid gap-3 sm:grid-cols-2">
                    {VEHICLE_FIELDS.map((field) =>
                      text(`automjeti.${field}`, { type: field === 'regjistrim_deri' ? 'date' : 'text', required: isRequired(scenario, 'automjeti', field), max: 30 }),
                    )}
                    {text('mpb_data', { type: 'date' })}
                  </div>
                </Section>
              )}

              {scenario === 'D' && (
                <Section title={t('fineDecision.sections.order')} testid="seksioni-urdhresa">
                  <Field label={label('d_veprimi')} htmlFor="vg-d_veprimi" required={editable} error={invalid('d_veprimi') ? t('fineDecision.required') : undefined}>
                    <Select id="vg-d_veprimi" value={form.d_veprimi ?? ''} onChange={onInput('d_veprimi')} disabled={!editable} invalid={invalid('d_veprimi')}>
                      <option value="">—</option>
                      <option value="nuk_ka_vepruar">{t('fineDecision.compliance.nuk_ka_vepruar')}</option>
                      <option value="pjeserisht">{t('fineDecision.compliance.pjeserisht')}</option>
                    </Select>
                  </Field>
                  {text('d_pershkrimi', { area: true, required: true })}
                  <div className="grid gap-3 sm:grid-cols-2">
                    {text('pv_meparshem_nr', { required: true, max: 40 })}
                    {text('pv_meparshem_data', { type: 'date', required: true })}
                  </div>
                </Section>
              )}

              <Section title={t('fineDecision.sections.fine')} testid="seksioni-gjoba">
                {v.verifiko_shumen && (
                  <Alert tone="amber">
                    <span className="inline-flex items-center gap-1.5" data-testid="verifiko-shumen">
                      <AlertTriangle size={14} aria-hidden="true" />
                      {t('fineDecision.verifyAmount')}
                    </span>
                  </Alert>
                )}
                <div className="grid gap-3 sm:grid-cols-2">
                  <Field label={label('neni_ndeshkues')} htmlFor="vg-neni_ndeshkues" required={editable} error={invalid('neni_ndeshkues') ? t('fineDecision.required') : undefined}>
                    <Mark show={isSuggested(v, form, 'neni_ndeshkues')} />
                    {penalOptions.length > 0 ? (
                      <Select id="vg-neni_ndeshkues" value={form.neni_ndeshkues ?? ''} onChange={onInput('neni_ndeshkues')} disabled={!editable}>
                        {penalOptions.map((o) => (
                          <option key={o.neni} value={o.neni}>
                            {o.neni} · {rangeText(o.intervalet) || t('fineDecision.noAmount')}
                          </option>
                        ))}
                      </Select>
                    ) : (
                      <Input id="vg-neni_ndeshkues" value={form.neni_ndeshkues ?? ''} onChange={onInput('neni_ndeshkues')} disabled={!editable} placeholder="165.1.15" maxLength={40} />
                    )}
                  </Field>
                  <Field
                    label={label('shuma')}
                    htmlFor="vg-shuma"
                    required={editable}
                    error={amountError ? t('fineDecision.amountRange', { ranges: rangeText(ranges) }) : invalid('shuma') ? t('fineDecision.required') : undefined}
                    hint={ranges.length ? t('fineDecision.amountHint', { ranges: rangeText(ranges) }) : undefined}
                  >
                    <Mark show={isSuggested(v, form, 'shuma')} />
                    <Input id="vg-shuma" type="number" min="1" step="1" value={form.shuma} onChange={onInput('shuma')} disabled={!editable} invalid={amountError || invalid('shuma')} data-testid="shuma" />
                  </Field>
                  {text('nr_fatures', { max: 40 })}
                  {text('data_vendimit', { type: 'date', required: true })}
                </div>
                <label className="flex items-center gap-2 text-meta text-ink">
                  <input id="vg-numri_manual" type="checkbox" checked={Boolean(form.numri_manual)} onChange={onInput('numri_manual')} disabled={!draftEditable} data-testid="numri-me-dore" />
                  {t('fineDecision.manualNumber')}
                </label>
                <p className="text-caption text-ink-2">{t('fineDecision.view.templateField', { days: v.shablloni.dite_pagese, account: v.shablloni.llogaria })}</p>
              </Section>

              <Section title={t('fineDecision.sections.basis')} testid="seksioni-baza">
                {v.nenet.length > 1 && (
                  <Field label={label('nr_katalogut')} htmlFor="vg-nr_katalogut">
                    <Select id="vg-nr_katalogut" value={form.nr_katalogut} onChange={onInput('nr_katalogut')} disabled={!editable}>
                      {v.nenet.map((n) => (
                        <option key={n.nr} value={n.nr}>
                          {n.neni}
                        </option>
                      ))}
                    </Select>
                  </Field>
                )}
                <p className="text-meta text-ink" data-testid="baza-teksti">
                  {v.baza_teksti}
                </p>
                {article?.shkelja && <p className="text-caption text-ink-2">{article.shkelja}</p>}
              </Section>

              <Section title={t('fineDecision.sections.reasoning')} testid="seksioni-arsyetimi">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-caption text-ink-2">{t('fineDecision.reasoningHint')}</span>
                  <div className="flex-1" />
                  {draftEditable && (
                    <Button size="sm" variant="soft" onClick={() => action(() => api.post(`/vendim-gjobe/${id}/arsyetimi`), t('fineDecision.rewritten'))} disabled={busy} data-testid="rishkruaj">
                      <RefreshCw size={14} aria-hidden="true" />
                      {t('fineDecision.rewrite')}
                    </Button>
                  )}
                </div>
                {form.arsyetimi.map((paragraph, index) => (
                  <Field key={index} label={t('fineDecision.paragraph', { n: index + 1 })} htmlFor={`vg-arsyetimi-${index}`}>
                    <Mark show={isSuggested(v, form, `arsyetimi.${index}`)} ai={v.arsyetimi_burimi === 'ai'} />
                    <Textarea id={`vg-arsyetimi-${index}`} value={paragraph} onChange={onInput(`arsyetimi.${index}`)} disabled={!editable} className="h-[130px]" maxLength={3000} />
                  </Field>
                ))}
              </Section>

              <Section title={t('fineDecision.sections.attachments')} testid="seksioni-bashkengjitjet">
                <label className="flex items-center gap-2 text-meta text-ink">
                  <input type="checkbox" checked={Boolean(form.foto_bashkangjitur)} onChange={onInput('foto_bashkangjitur')} disabled={!editable || (!v.foto_numri && !form.foto_bashkangjitur)} data-testid="me-foto" />
                  {t('fineDecision.photos', { count: v.foto_numri })}
                </label>
                <p className="text-caption text-ink-2">
                  {t('fineDecision.pvLine', { serial: v.procesverbali.numri_serik, date: docDate(v.procesverbali.data_fillimit) })}
                </p>
              </Section>

              <Section title={t('fineDecision.sections.texts')} testid="seksioni-tekstet">
                <p className="text-caption text-ink-2">{t('fineDecision.textsHint')}</p>
                {TEXT_BLOCKS.filter((key) => key !== 'foto' || form.foto_bashkangjitur).map((key) => {
                  const value = form.tekste[key] ?? ''
                  const own = value.trim() !== '' && value.trim() !== String(standardTexts[key] ?? '').trim()
                  return (
                    <Field key={key} label={t(`fineDecision.texts.${key}`)} htmlFor={`vg-tekste.${key}`}>
                      {own && (
                        <span className="text-caption font-semibold text-primary" data-testid="tekst-i-vete">
                          {t('fineDecision.textOwn')}
                        </span>
                      )}
                      <Textarea id={`vg-tekste.${key}`} value={value} onChange={onInput(`tekste.${key}`)} disabled={!editable} className="h-[110px]" maxLength={3000} data-testid={`tekst-${key}`} />
                      {editable && own && (
                        <button type="button" className="self-start text-caption font-semibold text-primary hover:underline" onClick={() => change(`tekste.${key}`, standardTexts[key] ?? '')} data-testid={`rikthe-${key}`}>
                          {t('fineDecision.textReset')}
                        </button>
                      )}
                    </Field>
                  )
                })}
              </Section>
            </div>
          </aside>
        )}
      </div>

      {issuing && (
        <ConfirmDialog
          title={t('fineDecision.issueTitle')}
          text={t('fineDecision.issueText', { amount: preview.shuma, number: form.numri_manual ? `${v.shablloni.prefiksi} Nr. ___` : t('fineDecision.nextNumber') })}
          confirmLabel={t('fineDecision.issue')}
          tone="primary"
          busy={busy}
          onClose={() => setIssuing(false)}
          onConfirm={async () => {
            const data = await action(() => api.post(`/vendim-gjobe/${id}/lesho`), null)
            setIssuing(false)
            if (data) toast(t('fineDecision.issued', { numri: data.numri }))
          }}
        />
      )}
      {askReason && (
        <ReasonDialog
          title={t('fineDecision.correction.reasonTitle')}
          label={t('fineDecision.correction.reasonLabel')}
          hint={t('fineDecision.correction.reasonHint')}
          confirmLabel={t('fineDecision.correction.save')}
          busy={busy}
          error={error}
          onClose={() => setAskReason(false)}
          onConfirm={saveCorrection}
        />
      )}
      {annulling && (
        <ReasonDialog
          title={t('fineDecision.annulTitle')}
          label={t('fineDecision.annulReason')}
          confirmLabel={t('fineDecision.annul')}
          busy={busy}
          onClose={() => setAnnulling(false)}
          onConfirm={async (reason) => {
            const data = await action(() => api.post(`/vendim-gjobe/${id}/anulo`, { arsyeja: reason }), t('fineDecision.annulledToast'))
            if (data) setAnnulling(false)
          }}
        />
      )}
    </div>
  )
}
