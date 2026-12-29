import { CheckCircle2, Eye, FileText, RotateCcw, Save, Scale, Sparkles, X } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import { Alert, Button, Card, Field, Input, Loading, Pill, Select, Textarea } from '../../components/ui'
import { dateTime } from '../../utils/date'
import { openFile } from '../../utils/download'
import {
  AUTOSAVE_DELAY_MS,
  OTHER_REASON,
  addableInspectors,
  byId,
  changedFields,
  deviationChange,
  deviationChoice,
  inspectorRow,
  isAiSuggestion,
  isVoluntary,
  measureChange,
  refusalChange,
  toForm,
  toggleId,
} from './helpers'
import PdfShikuesi from './PdfShikuesi'
import GjeneroVendim from '../vendim/GjeneroVendim'
import DirectionsButton from '../harta/Directions'
import { useToast } from '../../components/Toast'
import { statusTone } from '../../labels'
import { useAuth } from '../../auth/useAuth'
import { procesverbalCrumbs } from '../../nav/back'
import NenetDialog from '../puna/NenetDialog'

/* The procesverbal editor: the two pages of the official template as sections.
   Defaults and AI suggestions are already filled by the server; the inspector
   mostly picks from dropdowns / toggles. Changes are autosaved (only what
   changed); "Konfirmo përfundimin" locks it and generates the PDF. */

/** Two-button yes/no (or me/pa) toggle. */
function Toggle({ id, value, onChange, disabled, yes, no }) {
  const { t } = useTranslation()
  const option = (checked, label, next) => (
    <button
      type="button"
      role="radio"
      aria-checked={checked}
      disabled={disabled}
      onClick={() => onChange(next)}
      data-value={String(next)}
      className={`flex-1 px-4 py-2.5 text-meta font-semibold transition-colors disabled:cursor-not-allowed ${
        checked ? 'bg-primary text-white' : 'bg-surface text-ink-2 hover:bg-sunken'
      }`}
    >
      {label}
    </button>
  )
  return (
    <div id={id} role="radiogroup" className="flex overflow-hidden rounded-btn border border-line" data-toggle={id}>
      {option(value === true, yes ?? t('procesverbal.yes'), true)}
      <span className="w-px bg-line" />
      {option(value === false, no ?? t('procesverbal.no'), false)}
    </div>
  )
}

function AiBadge({ show }) {
  const { t } = useTranslation()
  if (!show) return null
  return (
    <span className="inline-flex items-center gap-1 text-caption font-semibold text-primary" data-testid="ai-sugjerim">
      <Sparkles size={13} aria-hidden="true" />
      {t('procesverbal.aiSuggestion')}
    </span>
  )
}

function Section({ title, page, children, testid }) {
  const { t } = useTranslation()
  return (
    <Card data-testid={testid}>
      <div className="flex items-center gap-2">
        <h2 className="text-card-title font-bold text-ink">{title}</h2>
        <div className="flex-1" />
        {page && <span className="text-caption text-ink-2">{t('procesverbal.page', { page })}</span>}
      </div>
      {children}
    </Card>
  )
}

function SaveIndicator({ state }) {
  const { t } = useTranslation()
  const text = {
    idle: '',
    dirty: t('procesverbal.unsaved'),
    saving: t('procesverbal.saving'),
    saved: state.at ? t('procesverbal.savedAt', { time: dateTime(state.at).slice(-5) }) : '',
    error: t('procesverbal.saveError'),
  }[state.state]
  const tone = state.state === 'error' ? 'text-danger' : state.state === 'saved' ? 'text-success' : 'text-ink-2'
  return (
    <span className={`text-meta font-medium ${tone}`} data-testid="autosave" data-state={state.state} aria-live="polite">
      {text}
    </span>
  )
}

export default function Procesverbali() {
  const { t } = useTranslation()
  const { user } = useAuth()
  const { id } = useParams()
  const [pv, setPv] = useState(null)
  const [options, setOptions] = useState(null)
  const [form, setForm] = useState(null)
  const [error, setError] = useState('')
  const toast = useToast()
  const [missing, setMissing] = useState([])
  const [saveState, setSaveState] = useState({ state: 'idle' })
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState(false)
  const [otherReason, setOtherReason] = useState(false) // "Tjetër" chosen, its text not written yet
  const [viewing, setViewing] = useState(false) // the PDF in the in-app viewer
  const [findingArticles, setFindingArticles] = useState(false) // STEP 40: "Gjej nenin" inside the procesverbal
  const navigate = useNavigate()
  const savedRef = useRef(null) // the form as last saved
  const formRef = useRef(null)
  const savingRef = useRef(false)

  useEffect(() => {
    // a superseded load (React's double effect in development) must not arrive after the inspector
    // started typing and replace the form (the typed text would be lost before the autosave)
    let current = true
    Promise.all([api.get(`/procesverbal/${id}`), api.get(`/procesverbal/${id}/opsionet`)])
      .then(([pvResponse, optionsResponse]) => {
        if (!current) return
        const initial = toForm(pvResponse.data)
        savedRef.current = initial
        formRef.current = initial
        setPv(pvResponse.data)
        setOptions(optionsResponse.data)
        setForm(initial)
      })
      .catch((err) => current && setError(errorMessage(err)))
    return () => {
      current = false
    }
  }, [id])

  const editable = Boolean(pv?.mund_ta_ndryshoje)
  const listPath = user.role === 'drejtor' ? '/drejtor/procesverbalet' : '/inspektor/procesverbalet'

  const save = useCallback(async () => {
    if (savingRef.current) return false
    const snapshot = formRef.current
    const changes = changedFields(savedRef.current, snapshot)
    if (Object.keys(changes).length === 0) return true
    savingRef.current = true
    setSaveState({ state: 'saving' })
    try {
      const { data } = await api.patch(`/procesverbal/${id}`, changes)
      savedRef.current = snapshot
      setPv(data)
      const pending = Object.keys(changedFields(snapshot, formRef.current)).length > 0
      setSaveState({ state: pending ? 'dirty' : 'saved', at: new Date() })
      return true
    } catch (err) {
      setSaveState({ state: 'error' })
      setError(errorMessage(err))
      return false
    } finally {
      savingRef.current = false
    }
  }, [id])

  // Autosave: shortly after the last change, send only what changed.
  useEffect(() => {
    if (!form || !editable) return undefined
    if (Object.keys(changedFields(savedRef.current, form)).length === 0) return undefined
    const timer = setTimeout(save, AUTOSAVE_DELAY_MS)
    return () => clearTimeout(timer)
  }, [form, editable, save, saveState])

  /** Set several form fields at once (one autosave). */
  const setMany = (values) => {
    setForm((current) => {
      const next = { ...current, ...values }
      formRef.current = next
      return next
    })
    setSaveState((current) => (current.state === 'saving' ? current : { state: 'dirty' }))
    setMissing((current) => current.filter((f) => !(f in values)))
  }
  const set = (field) => (value) => setMany({ [field]: value })
  const onInput = (field) => (event) => set(field)(event.target.value)

  async function saveNow() {
    setError('')
    if (await save()) toast(t('procesverbal.draftSaved'))
  }

  async function confirm() {
    setError('')
    setBusy(true)
    try {
      if (!(await save())) return
      const { data } = await api.post(`/procesverbal/${id}/perfundo`)
      const fresh = toForm(data)
      savedRef.current = fresh
      formRef.current = fresh
      setPv(data)
      setForm(fresh)
      setMissing([])
      toast(t('procesverbal.confirmed', { serial: data.numri_serik }))
    } catch (err) {
      const body = err.response?.data
      if (body?.code === 'procesverbal_incomplete') setMissing(body.mungojne ?? [])
      setError(errorMessage(err))
    } finally {
      setBusy(false)
      setConfirming(false)
    }
  }

  async function reopen() {
    setError('')
    setBusy(true)
    try {
      const { data } = await api.post(`/procesverbal/${id}/rihap`)
      toast(t('procesverbal.reopened'))
      // STEP 40: a reopened procesverbal is a draft again, the inspector's work: the director goes back to the list
      if (user.role === 'drejtor') {
        navigate('/drejtor/procesverbalet', { replace: true })
        return
      }
      setPv(data)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }


  if (!pv || !form || !options) {
    // while it loads, its case (the "←" target) is not known yet: no "←" until then (a quick click went to
    // the list of procesverbals instead of the case); after an error, the list
    return (
      <AppShell title={t('procesverbal.title')} back={pv ? `/kerkesat/${pv.kerkesa_id}/kategorizim` : error ? listPath : false}
        crumbs={procesverbalCrumbs(user.role, null, { key: 'procesverbal.title' })}>
        {error ? <Alert>{error}</Alert> : <Loading />}
      </AppShell>
    )
  }

  const disabled = !editable
  const invalid = (field) => missing.includes(field)
  const label = (field) => t(`procesverbal.fields.${field}`)
  const textField = (field, { area = false, max, hint } = {}) => (
    <Field label={label(field)} htmlFor={`pv-${field}`} error={invalid(field) ? t('procesverbal.required') : undefined} hint={hint}>
      <AiBadge show={isAiSuggestion(pv, form, field)} />
      {area ? (
        <Textarea id={`pv-${field}`} value={form[field]} onChange={onInput(field)} disabled={disabled} invalid={invalid(field)} maxLength={max ?? 10000} />
      ) : (
        <Input id={`pv-${field}`} value={form[field]} onChange={onInput(field)} disabled={disabled} invalid={invalid(field)} maxLength={max ?? 255} />
      )}
    </Field>
  )
  const rows = form.inspektoret
  const setRow = (index, key) => (event) => set('inspektoret')(rows.map((r, i) => (i === index ? { ...r, [key]: event.target.value } : r)))
  const pickedBazat = form.bazat.map((bazaId) => options.bazat.find((b) => b.id === bazaId) ?? pv.bazat.find((b) => b.id === bazaId)).filter(Boolean)
  const freeBazat = options.bazat.filter((b) => b.aktiv && !form.bazat.includes(b.id))
  const pickedSamples = form.mostrat.map((sampleId) => byId(options.mostrat, sampleId) ?? byId(pv.mostrat, sampleId)).filter(Boolean)
  const freeSamples = options.mostrat.filter((m) => m.aktiv && !form.mostrat.includes(m.id))
  const inspectionType = byId(options.llojet_inspektimit, form.lloji_inspektimit_id) ?? (
    String(pv.lloji_inspektimit_id ?? '') === form.lloji_inspektimit_id ? pv.lloji_inspektimit : undefined)
  const deviation = deviationChoice(form, otherReason)
  const measure = byId(options.masat, form.masa_id)
  // a confirmed procesverbal keeps the date label it was saved with
  const dateLabel = (!editable && pv.masa_emri_dates) || measure?.emri_dates || pv.masa_emri_dates || label('masa_data')
  const showMeasureDate = Boolean(measure?.kerkon_date || form.masa_data)
  const openDocument = (attachmentId) =>
    openFile(`/attachments/${attachmentId}/download`).catch((err) => setError(errorMessage(err)))

  return (
    <AppShell
      title={t('procesverbal.titleWithSerial', { serial: pv.numri_serik })}
      subtitle={t('procesverbal.subtitle', { numri: pv.numri_gjurmimit })}
      back={user.role === 'drejtor' ? listPath : `/kerkesat/${pv.kerkesa_id}/kategorizim`}
      crumbs={procesverbalCrumbs(user.role, { id: pv.kerkesa_id, numri: pv.numri_gjurmimit }, { text: t('procesverbal.titleWithSerial', { serial: pv.numri_serik }) })}
    >
      <div className="sticky top-16 z-10 -mx-1 flex flex-wrap items-center gap-2.5 rounded-card border border-line bg-surface/95 px-4 py-3 backdrop-blur print:static" data-testid="pv-toolbar">
        <Pill tone={statusTone('procesverbal', pv.status)}>{t(`procesverbal.status.${pv.status}`)}</Pill>
        {editable && <SaveIndicator state={saveState} />}
        {!editable && pv.status === 'perfunduar' && (
          <span className="text-meta text-ink-2">
            {t('procesverbal.confirmedBy', {
              name: pv.perfunduar_nga ? `${pv.perfunduar_nga.emri} ${pv.perfunduar_nga.mbiemri}` : '—',
              date: dateTime(pv.perfunduar_at),
            })}
          </span>
        )}
        <div className="flex-1" />
        {editable && (
          <>
            <Button size="sm" variant="secondary" onClick={saveNow} disabled={busy} data-testid="ruaj-draft">
              <Save size={15} aria-hidden="true" />
              {t('procesverbal.saveDraft')}
            </Button>
            <Button size="sm" onClick={() => setConfirming(true)} disabled={busy} data-testid="konfirmo">
              <CheckCircle2 size={15} aria-hidden="true" />
              {t('procesverbal.confirm')}
            </Button>
          </>
        )}
        {pv.pdf_attachment_id && (
          <Button size="sm" variant="secondary" onClick={() => setViewing(true)} data-testid="shiko-pdf">
            <Eye size={15} aria-hidden="true" />
            {t('procesverbal.viewPdf')}
          </Button>
        )}
        {/* STEP 35: "Gjenero vendim për gjobë" — for the case team; the others see an existing decision */}
        <GjeneroVendim
          procesverbalId={pv.id}
          state={pv.vendim_gjobe}
          canCreate={user.role === 'inspektor' && (options?.ekipi_ids ?? []).includes(user.id)}
          articles={pv.nenet}
        />
        {pv.mund_ta_rihape && (
          <Button size="sm" variant="secondary" onClick={reopen} disabled={busy} data-testid="rihap">
            <RotateCcw size={15} aria-hidden="true" />
            {t('procesverbal.reopen')}
          </Button>
        )}
      </div>

      {error && (
        <Alert onClose={() => setError('')}>
          {error}
          {missing.length > 0 && (
            <span className="mt-1 block" data-testid="mungojne">
              {missing.map((field) => label(field)).join(' · ')}
            </span>
          )}
        </Alert>
      )}

      <Section title={t('procesverbal.sections.details')} page={1} testid="seksioni-te-dhenat">
        <div className="grid gap-3.5 sm:grid-cols-2">
          <Field label={label('numri_serik')}>
            <Input value={pv.numri_serik} disabled readOnly data-testid="numri-serik" />
          </Field>
          {textField('numri_references', { max: 60 })}
          <Field label={label('data_fillimit')} htmlFor="pv-data_fillimit" error={invalid('data_fillimit') ? t('procesverbal.required') : undefined}>
            <Input id="pv-data_fillimit" type="date" value={form.data_fillimit} onChange={onInput('data_fillimit')} disabled={disabled} invalid={invalid('data_fillimit')} />
          </Field>
          <Field label={label('ora_fillimit')} htmlFor="pv-ora_fillimit" error={invalid('ora_fillimit') ? t('procesverbal.required') : undefined}>
            <Input id="pv-ora_fillimit" type="time" value={form.ora_fillimit} onChange={onInput('ora_fillimit')} disabled={disabled} invalid={invalid('ora_fillimit')} />
          </Field>
        </div>
        {textField('subjekti', { max: 160 })}
        <div className="grid gap-3.5 sm:grid-cols-2">
          {textField('udhehequr_nga', { max: 160 })}
          {textField('adresa')}
        </div>
        {/* STEP 37: the route from the municipality building to the case's point */}
        <div className="flex flex-wrap items-center gap-2" data-testid="pv-vendndodhja">
          <DirectionsButton origin={pv.komuna} point={pv.vendndodhja} testid="pv-directions" />
          {pv.vendndodhja?.vendbanimi && <span className="text-caption text-ink-2">{pv.vendndodhja.vendbanimi}</span>}
        </div>
      </Section>

      <Section title={t('procesverbal.sections.team')} page={1} testid="seksioni-ekipi">
        <p className="text-caption text-ink-2">{t('procesverbal.teamHint')}</p>
        {invalid('inspektoret') && <Alert>{t('procesverbal.teamRequired')}</Alert>}
        <ul className="flex flex-col gap-2.5" data-testid="inspektoret-pv">
          {rows.map((row, index) => (
            <li key={`${row.inspektori_id ?? 'x'}-${index}`} className="flex flex-col gap-2 rounded-item bg-sunken p-3" data-id={row.inspektori_id}>
              <div className="flex items-center gap-2">
                <span className="text-meta font-semibold text-ink">{row.emri_plote || '—'}</span>
                {index === 0 && <Pill tone="teal">{t('procesverbal.contactPerson')}</Pill>}
                {isVoluntary(row, options.ekipi_ids) && (
                  <span data-testid="vullnetar">
                    <Pill tone="amber">{t('procesverbal.voluntary')}</Pill>
                  </span>
                )}
                <div className="flex-1" />
                {editable && (
                  <button
                    type="button"
                    onClick={() => set('inspektoret')(rows.filter((_, i) => i !== index))}
                    aria-label={t('procesverbal.removeInspector', { name: row.emri_plote })} title={t('procesverbal.removeInspector', { name: row.emri_plote })}
                    className="rounded-sm p-1 text-ink-2 hover:bg-surface hover:text-danger"
                    data-testid="hiq-inspektor"
                  >
                    <X size={16} />
                  </button>
                )}
              </div>
              <div className="grid gap-2 sm:grid-cols-2">
                <Field label={t('procesverbal.fields.emri_plote')}>
                  <Input value={row.emri_plote} onChange={setRow(index, 'emri_plote')} disabled={disabled} maxLength={160} />
                </Field>
                <Field label={t('procesverbal.fields.nr_karteles')}>
                  <Input value={row.nr_karteles ?? ''} onChange={setRow(index, 'nr_karteles')} disabled={disabled} maxLength={40} data-field="nr_karteles" />
                </Field>
                {index === 0 && (
                  <>
                    <Field label={t('procesverbal.fields.email')}>
                      <Input value={row.email ?? ''} onChange={setRow(index, 'email')} disabled={disabled} maxLength={160} />
                    </Field>
                    <Field label={t('procesverbal.fields.telefoni')}>
                      <Input value={row.telefoni ?? ''} onChange={setRow(index, 'telefoni')} disabled={disabled} maxLength={30} />
                    </Field>
                  </>
                )}
              </div>
            </li>
          ))}
        </ul>
        {editable && addableInspectors(options.inspektoret, rows).length > 0 && (
          <Field label={t('procesverbal.addInspector')} htmlFor="pv-shto-inspektor">
            <Select
              id="pv-shto-inspektor"
              value=""
              onChange={(event) => {
                const inspector = options.inspektoret.find((i) => i.id === Number(event.target.value))
                if (inspector) set('inspektoret')([...rows, inspectorRow(inspector)])
              }}
            >
              <option value="">{t('procesverbal.chooseInspector')}</option>
              {addableInspectors(options.inspektoret, rows).map((i) => (
                <option key={i.id} value={i.id}>
                  {i.emri} {i.mbiemri}
                </option>
              ))}
            </Select>
          </Field>
        )}
      </Section>

      <Section title={t('procesverbal.fields.bazat')} page={1} testid="seksioni-bazat">
        {pickedBazat.length === 0 && <p className="text-meta text-ink-2">{t('procesverbal.noBases')}</p>}
        <ul className="flex flex-wrap gap-2" data-testid="bazat-zgjedhura">
          {pickedBazat.map((baza) => (
            <li key={baza.id} className="flex items-center gap-1.5 rounded-pill bg-primary-tint py-1 pr-1.5 pl-3 text-meta font-semibold text-primary" data-id={baza.id}>
              {baza.attachment_id ? (
                <button type="button" onClick={() => openDocument(baza.attachment_id)} className="inline-flex items-center gap-1 hover:underline" title={t('bases.openFile')}>
                  <FileText size={13} aria-hidden="true" />
                  {baza.titulli}
                </button>
              ) : (
                baza.titulli
              )}
              {editable && (
                <button type="button" onClick={() => set('bazat')(toggleId(form.bazat, baza.id))} aria-label={t('procesverbal.removeBase', { title: baza.titulli })} title={t('procesverbal.removeBase', { title: baza.titulli })} className="rounded-full p-0.5 hover:bg-surface">
                  <X size={13} />
                </button>
              )}
            </li>
          ))}
        </ul>
        {editable && (
          <Select
            id="pv-bazat"
            value=""
            aria-label={t('procesverbal.addBase')}
            onChange={(event) => event.target.value && set('bazat')(toggleId(form.bazat, Number(event.target.value)))}
            disabled={freeBazat.length === 0}
          >
            <option value="">{freeBazat.length ? t('procesverbal.addBase') : t('procesverbal.noMoreBases')}</option>
            {freeBazat.map((b) => (
              <option key={b.id} value={b.id}>
                {b.titulli}
              </option>
            ))}
          </Select>
        )}
      </Section>

      <Section title={t('procesverbal.sections.type')} page={1} testid="seksioni-lloji">
        <div className="grid gap-3.5 sm:grid-cols-2">
          <Field
            label={label('lloji_inspektimit_id')}
            htmlFor="pv-lloji_inspektimit"
            error={invalid('lloji_inspektimit_id') ? t('procesverbal.required') : undefined}
            hint={inspectionType?.pershkrimi || undefined}
          >
            <Select id="pv-lloji_inspektimit" value={form.lloji_inspektimit_id} onChange={onInput('lloji_inspektimit_id')} disabled={disabled} invalid={invalid('lloji_inspektimit_id')}>
              <option value="">{t('procesverbal.choose')}</option>
              {options.llojet_inspektimit.map((type) => (
                <option key={type.id} value={String(type.id)}>
                  {type.titulli}
                </option>
              ))}
            </Select>
            {inspectionType?.attachment_id && (
              <button
                type="button"
                onClick={() => openDocument(inspectionType.attachment_id)}
                className="inline-flex items-center gap-1 self-start text-meta font-semibold text-primary hover:underline"
                data-testid="lloji-dokumenti"
              >
                <FileText size={14} aria-hidden="true" />
                {t('procesverbal.viewDocument')}
              </button>
            )}
          </Field>
          <Field label={label('me_miratim')}>
            <Toggle id="pv-me_miratim" value={form.me_miratim} onChange={set('me_miratim')} disabled={disabled} yes={t('procesverbal.withApproval')} no={t('procesverbal.withoutApproval')} />
          </Field>
        </div>
        {!form.me_miratim && textField('arsyeja_pa_miratim', { area: true })}
        <div className="grid gap-3.5 sm:grid-cols-3">
          {['pranimi_refuzuar', 'munguar_perfaqesuesi', 'miratimi_fizikisht'].map((field) => (
            <Field key={field} label={label(field)}>
              <Toggle
                id={`pv-${field}`}
                value={form[field]}
                onChange={field === 'pranimi_refuzuar' ? (value) => setMany(refusalChange(value)) : set(field)}
                disabled={disabled}
              />
            </Field>
          ))}
        </div>
        {form.pranimi_refuzuar && textField('pranimi_refuzuar_pershkrimi', { area: true })}
        <div className="grid gap-3.5 sm:grid-cols-2">
          <Field label={label('devijimi_arsyeja_id')} htmlFor="pv-devijimi_arsyeja">
            <Select
              id="pv-devijimi_arsyeja"
              value={deviation}
              onChange={(event) => {
                setOtherReason(event.target.value === OTHER_REASON)
                setMany(deviationChange(event.target.value))
              }}
              disabled={disabled}
            >
              <option value="">{t('procesverbal.noDeviation')}</option>
              {options.arsyet.map((reason) => (
                <option key={reason.id} value={String(reason.id)}>
                  {reason.emri}
                </option>
              ))}
              <option value={OTHER_REASON}>{t('procesverbal.otherReason')}</option>
            </Select>
          </Field>
          {deviation === OTHER_REASON && textField('devijimi_tjeter')}
        </div>
      </Section>

      <Section title={t('procesverbal.sections.object')} page={1} testid="seksioni-objekti">
        {textField('objekti_inspektuar', { area: true })}
        <Field label={label('mostrat')} htmlFor="pv-mostrat">
          {pickedSamples.length === 0 && <p className="text-meta text-ink-2">{t('procesverbal.noSamples')}</p>}
          <ul className="flex flex-wrap gap-2" data-testid="mostrat-zgjedhura">
            {pickedSamples.map((sample) => (
              <li key={sample.id} className="flex items-center gap-1.5 rounded-pill bg-primary-tint py-1 pr-1.5 pl-3 text-meta font-semibold text-primary" data-id={sample.id}>
                {sample.emri}
                {editable && (
                  <button type="button" onClick={() => set('mostrat')(toggleId(form.mostrat, sample.id))} aria-label={t('procesverbal.removeSample', { name: sample.emri })} title={t('procesverbal.removeSample', { name: sample.emri })} className="rounded-full p-0.5 hover:bg-surface">
                    <X size={13} />
                  </button>
                )}
              </li>
            ))}
          </ul>
          {editable && (
            <Select
              id="pv-mostrat"
              value=""
              onChange={(event) => event.target.value && set('mostrat')(toggleId(form.mostrat, Number(event.target.value)))}
              disabled={freeSamples.length === 0}
            >
              <option value="">{freeSamples.length ? t('procesverbal.addSample') : t('procesverbal.noMoreSamples')}</option>
              {freeSamples.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.emri}
                </option>
              ))}
            </Select>
          )}
        </Field>
      </Section>

      <Section title={t('procesverbal.fields.gjetjet')} page={2} testid="seksioni-gjetjet">
        {textField('gjetjet', { area: true })}
      </Section>

      <Section title={t('procesverbal.sections.subject')} page={2} testid="seksioni-subjekti">
        {textField('pretendimet_subjektit', { area: true })}
        {textField('verejtjet_subjektit', { area: true })}
      </Section>

      <Section title={t('procesverbal.sections.decisions')} page={2} testid="seksioni-vendimet">
        <div className="grid gap-3.5 sm:grid-cols-2">
          <Field label={label('masa_id')} htmlFor="pv-masa_id">
            <Select id="pv-masa_id" value={form.masa_id} onChange={(event) => setMany(measureChange(options.masat, event.target.value))} disabled={disabled}>
              <option value="">{t('procesverbal.choose')}</option>
              {options.masat.map((m) => (
                <option key={m.id} value={String(m.id)}>
                  {m.rendi}. {t(`escalation.${m.rendi}`, { defaultValue: m.emri })}
                </option>
              ))}
            </Select>
          </Field>
          {showMeasureDate && (
            <Field label={dateLabel} htmlFor="pv-masa_data" error={invalid('masa_data') ? t('procesverbal.required') : undefined}>
              <Input id="pv-masa_data" type="date" value={form.masa_data} onChange={onInput('masa_data')} disabled={disabled} invalid={invalid('masa_data')} />
            </Field>
          )}
        </div>
        <div className="flex flex-col gap-2 rounded-item bg-sunken p-3" data-testid="nenet-pv">
          <div className="flex items-center gap-2">
            <Scale size={15} className="text-primary" aria-hidden="true" />
            <span className="text-meta font-semibold text-ink">{t('procesverbal.confirmedArticles')}</span>
            <div className="flex-1" />
            {editable && (
              <Button size="sm" variant="secondary" onClick={() => setFindingArticles(true)} data-testid="gjej-nenin">
                <Scale size={14} aria-hidden="true" />
                {t('work.articles.find')}
              </Button>
            )}
            <Link to={`/kerkesat/${pv.kerkesa_id}/kategorizim`} className="text-meta font-semibold text-primary hover:underline" data-testid="nenet-kerkesa">
              {t('procesverbal.articlesOnRequest')}
            </Link>
          </div>
          {findingArticles && (
            <NenetDialog kerkesaId={pv.kerkesa_id} onClose={() => setFindingArticles(false)}
              onSaved={(nenet) => setPv((current) => ({ ...current, nenet }))} />
          )}
          {pv.nenet.length === 0 ? (
            <p className="text-caption text-ink-2" data-testid={editable ? undefined : 'pa-nene'}>
              {editable ? t('procesverbal.noConfirmedArticles') : t('articles.noneChosen')}
            </p>
          ) : (
            <ul className="flex flex-col gap-1">
              {pv.nenet.map((n) => (
                <li key={n.nr_katalogut} className="text-meta text-ink" data-nr={n.nr_katalogut}>
                  <span className="font-semibold">{n.neni}</span>
                  {n.shkelja ? ` — ${n.shkelja}` : ''}
                </li>
              ))}
            </ul>
          )}
          {editable && <span className="text-caption text-ink-2">{t('procesverbal.articlesHint')}</span>}
        </div>
        {textField('vendimi_detaje', { area: true })}
      </Section>

      <Section title={t('procesverbal.sections.end')} page={2} testid="seksioni-perfundimi">
        <div className="grid gap-3.5 sm:grid-cols-2">
          <Field label={label('data_perfundimit')} htmlFor="pv-data_perfundimit" hint={t('procesverbal.endDateHint')}>
            <Input id="pv-data_perfundimit" type="date" value={form.data_perfundimit} onChange={onInput('data_perfundimit')} disabled={disabled} />
          </Field>
          <Field label={label('ora_perfundimit')} htmlFor="pv-ora_perfundimit" error={invalid('ora_perfundimit') ? t('procesverbal.required') : undefined}>
            <Input id="pv-ora_perfundimit" type="time" value={form.ora_perfundimit} onChange={onInput('ora_perfundimit')} disabled={disabled} invalid={invalid('ora_perfundimit')} />
          </Field>
        </div>
        <div className="flex flex-col gap-1 rounded-item bg-sunken p-3">
          <span className="text-meta font-semibold text-ink">{t('procesverbal.signatures')}</span>
          <span className="text-caption text-ink-2">{t('procesverbal.signaturesHint')}</span>
          <span className="text-meta text-ink">{rows.map((r) => r.emri_plote).filter(Boolean).join(' · ') || '—'}</span>
        </div>
      </Section>

      {viewing && (
        <PdfShikuesi path={`/procesverbal/${id}/pdf`} title={t('procesverbal.pdfTitle', { serial: pv.numri_serik })} onClose={() => setViewing(false)} />
      )}

      {confirming && (
        <div className="fixed inset-0 z-30 flex items-center justify-center bg-ink/40 px-4" onMouseDown={() => setConfirming(false)}>
          <div
            role="dialog"
            aria-modal="true"
            aria-label={t('procesverbal.confirmTitle')}
            data-testid="dialog"
            onMouseDown={(event) => event.stopPropagation()}
            className="flex w-full max-w-[480px] flex-col gap-3.5 rounded-card border border-line bg-surface px-5 py-[18px] shadow-xl"
          >
            <h2 className="text-card-title font-bold text-ink">{t('procesverbal.confirmTitle')}</h2>
            <p className="text-body text-ink-2">{t('procesverbal.confirmText')}</p>
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setConfirming(false)}>
                {t('common.cancel')}
              </Button>
              <Button onClick={confirm} disabled={busy} data-testid="konfirmo-po">
                {busy ? t('common.saving') : t('procesverbal.confirm')}
              </Button>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  )
}
