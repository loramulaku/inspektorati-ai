import { AlertTriangle, Ban, CheckCircle2, Printer, RefreshCw, Sparkles } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router-dom'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import { useToast } from '../../components/Toast'
import { Alert, Button, Card, ConfirmDialog, Field, Input, Loading, Pill, ReasonDialog, Select, Textarea } from '../../components/ui'
import { useAuth } from '../../auth/useAuth'
import { panelPath } from '../../nav/back'
import { dateTime } from '../../utils/date'
import {
  AUTOSAVE_DELAY_MS,
  PARTY_BY_SCENARIO,
  STATUS_TONE,
  VEHICLE_FIELDS,
  hasVehicle,
  isRequired,
  isSuggested,
  localDay,
  opensRegister,
  patchBody,
  previewOf,
  rangesOf,
  reconcile,
  setPath,
  toForm,
} from './helpers'
import { SCENARIOS, amountAllowed, buildDocument, copiesNote, docDate, missingFields, rangeText } from './tekst'
import VendimDokument from './VendimDokument'

/* "Vendim për ndëshkim me gjobë" (STEP 35): the form on the left (Skenari, Pala, Automjeti, Gjoba,
   Baza ligjore, Arsyetimi, Bashkëngjitjet), the live preview on the right — the same blocks the printed
   copy uses. Autosaved; what the system / AI filled is marked until edited. "Lësho vendimin" numbers and
   locks it; then delivered / paid / appeals, the director annuls; "Printo" prints it on Letter paper. */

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
    <Card data-testid={testid}>
      <h2 className="text-card-title font-bold text-ink">{title}</h2>
      {children}
    </Card>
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

export default function VendimGjobe() {
  const { t } = useTranslation()
  const { id } = useParams()
  const { user } = useAuth()
  const toast = useToast()
  const [v, setV] = useState(null)
  const [form, setForm] = useState(null)
  const [error, setError] = useState('')
  const [saveState, setSaveState] = useState('idle')
  const [busy, setBusy] = useState(false)
  const [issuing, setIssuing] = useState(false)
  const [annulling, setAnnulling] = useState(false)
  const pending = useRef(new Set())
  const formRef = useRef(null)
  const timer = useRef(null)
  const saving = useRef(Promise.resolve())

  useEffect(() => {
    api
      .get(`/vendim-gjobe/${id}`)
      .then(({ data }) => {
        setV(data)
        setForm(toForm(data))
      })
      .catch((err) => setError(errorMessage(err)))
    return () => clearTimeout(timer.current)
  }, [id])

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
      setV(data)
      setForm(toForm(data))
    } catch {
      // the message already shown says why nothing was saved
    }
    return true
  }, [id])

  const flush = useCallback(() => {
    clearTimeout(timer.current)
    saving.current = saving.current.then(async () => {
      const paths = [...pending.current]
      const current = formRef.current
      if (!paths.length || !current) return
      const body = patchBody(current, paths, rangesOf(vRef.current, current))
      pending.current = new Set()
      if (!Object.keys(body).length) {
        setSaveState('idle')
        return
      }
      setSaveState('saving')
      try {
        const { data } = await api.patch(`/vendim-gjobe/${id}`, body)
        setV(data)
        setForm((latest) => reconcile(latest, data, [...pending.current]))
        setSaveState(pending.current.size ? 'dirty' : 'saved')
      } catch (err) {
        setError(errorMessage(err))
        setSaveState((await lockedElsewhere(err)) ? 'idle' : 'error')
      }
    })
    return saving.current
  }, [id, lockedElsewhere])

  function change(path, value) {
    setForm((current) => setPath(current, path, value))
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
      setV(data)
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

  if (!v || !form) {
    return (
      <AppShell title={t('fineDecision.title')} crumbs={[{ key: 'nav.panel', to: panelPath(user.role) }, { key: 'nav.fineDecisions', to: '/vendimet-gjobe' }, { key: 'fineDecision.title' }]}>
        {error ? <Alert>{error}</Alert> : <Loading />}
      </AppShell>
    )
  }

  const editable = v.mund_ta_ndryshoje
  const preview = previewOf(v, form, ranges)
  const blocks = buildDocument(preview, v.shablloni)
  const gaps = missingFields(preview)
  const invalid = (path) => editable && gaps.includes(path)
  const amountError = form.shuma !== '' && !amountAllowed(form.shuma, ranges)
  const article = v.nenet.find((n) => n.nr === Number(form.nr_katalogut))
  const penalOptions = article?.opsionet ?? []
  const label = (path) => t(`fineDecision.fields.${path}`)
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

  return (
    <AppShell
      title={title}
      subtitle={t('fineDecision.subtitle', { serial: v.procesverbali.numri_serik, numri: v.numri_gjurmimit })}
      back={user.role === 'admin' ? '/vendimet-gjobe' : `/procesverbal/${v.procesverbal_id}`}
      crumbs={[
        { key: 'nav.panel', to: panelPath(user.role) },
        { key: 'nav.fineDecisions', to: '/vendimet-gjobe' },
        // the admin has no procesverbal page: the serial only as text
        { text: v.procesverbali.numri_serik, to: user.role === 'admin' ? undefined : `/procesverbal/${v.procesverbal_id}` },
        { text: v.numri ?? t('fineDecision.title') },
      ]}
    >
      <div className="sticky top-0 z-10 -mx-1 flex flex-wrap items-center gap-2.5 rounded-card border border-line bg-white/95 px-4 py-3 backdrop-blur print:hidden" data-testid="vendim-toolbar">
        <Pill tone={STATUS_TONE[v.statusi]}>{t(`fineDecision.status.${v.statusi}`)}</Pill>
        {editable && <SaveState state={saveState} />}
        {editable && (
          <span className={`text-meta font-semibold ${gaps.length ? 'text-danger' : 'text-success'}`} data-testid="mungojne" data-count={gaps.length}>
            {gaps.length ? t('fineDecision.missing', { count: gaps.length }) : t('fineDecision.complete')}
          </span>
        )}
        {v.statusi !== 'draft' && v.leshuar_nga_person && (
          <span className="text-meta text-ink-2">
            {t('fineDecision.issuedBy', { name: `${v.leshuar_nga_person.emri} ${v.leshuar_nga_person.mbiemri}`, date: dateTime(v.leshuar_at) })}
          </span>
        )}
        <div className="flex-1" />
        {editable && (
          <Button size="sm" onClick={() => setIssuing(true)} disabled={busy || gaps.length > 0 || amountError} data-testid="lesho" title={gaps.length ? t('fineDecision.missing', { count: gaps.length }) : undefined}>
            <CheckCircle2 size={15} aria-hidden="true" />
            {t('fineDecision.issue')}
          </Button>
        )}
        {v.statusi === 'leshuar' && (
          <>
            <span className="text-caption text-ink-2" data-testid="kopjet">{copiesNote(v.shablloni)}</span>
            <Button size="sm" variant="secondary" onClick={() => window.print()} data-testid="printo">
              <Printer size={15} aria-hidden="true" />
              {t('procesverbal.print')}
            </Button>
          </>
        )}
        {v.mund_ta_anuloje && (
          <Button size="sm" variant="destructive" onClick={() => setAnnulling(true)} disabled={busy} data-testid="anulo">
            <Ban size={15} aria-hidden="true" />
            {t('fineDecision.annul')}
          </Button>
        )}
      </div>

      {error && <Alert onClose={() => setError('')}>{error}</Alert>}
      {v.statusi === 'anuluar' && (
        <Alert tone="amber">
          {t('fineDecision.annulled', { name: v.anuluar_nga_person ? `${v.anuluar_nga_person.emri} ${v.anuluar_nga_person.mbiemri}` : '—', date: dateTime(v.anuluar_at) })}{' '}
          “{v.arsyeja_anulimit}”
        </Alert>
      )}
      {v.statusi === 'draft' && !editable && <Alert tone="teal">{t('fineDecision.readOnlyDraft')}</Alert>}

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)] xl:items-start">
        <div className="vendim-editori flex flex-col gap-4" data-testid="vendim-form">
          {v.statusi !== 'draft' && <FollowUp key={`${v.updated_at}-${v.statusi}`} v={v} role={user.role} onSaved={(data, message) => { setV(data); setForm(toForm(data)); toast(message) }} onError={setError} />}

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
              <input type="checkbox" checked={Boolean(form.numri_manual)} onChange={onInput('numri_manual')} disabled={!editable} data-testid="numri-me-dore" />
              {t('fineDecision.manualNumber')}
            </label>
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
              {editable && (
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
        </div>

        <div className="xl:sticky xl:top-20" data-testid="vendim-paraqitja">
          <VendimDokument blocks={blocks} printable={v.statusi === 'leshuar'} />
        </div>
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
    </AppShell>
  )
}
