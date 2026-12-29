import { Check, FileText, Lock, Save, Sparkles } from 'lucide-react'
import { useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { Button, Card, Field, Pill, Select } from '../../components/ui'
import { OTHER_REASON, deviationChange, refusalChange, typeBoxStatus } from './helpers'

/* STEP 42: "Lloji dhe miratimi" of the procesverbal, redesigned (before: a dropdown, a two-button toggle and three
   more toggles under one title, with no word on what to do). Now:
   - a title, one line of help and the box's state as a badge (waiting for a type / without approval and no
     reason yet / with approval / without approval, reason given);
   - 1. the inspection type as cards, each with its one-line explanation; the system's suggestion is preselected
     when the procesverbal is created and carries "Sugjeruar" and its reason;
   - 2. the approval as two cards ("Me miratim" / "Pa miratim", one line each); without approval, its reason;
   - 3. the circumstances (refused, representative missing, approval on paper, deviation) as before;
   - one primary action, "Ruaj llojin dhe miratimin" (the form also saves itself); read-only for whoever may not
     change it (the director, a confirmed procesverbal): the choices shown, nothing to press.
   The controls keep their ids (#pv-lloji_inspektimit, #pv-me_miratim) and are real radio groups (← → ↑ ↓). */

/** A radio group of cards; arrow keys move the choice (and the focus), as in a native radio group. */
function CardChoice({ id, value, options, onChange, disabled, columns = 'sm:grid-cols-2', label, testid }) {
  const refs = useRef([])
  const index = options.findIndex((option) => option.value === value)
  function move(event, from) {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key]
    if (!step || disabled) return
    event.preventDefault()
    const next = (from + step + options.length) % options.length
    onChange(options[next].value)
    refs.current[next]?.focus()
  }
  return (
    <div id={id} role="radiogroup" aria-label={label} aria-disabled={disabled || undefined} className={`grid gap-2.5 ${columns}`} data-testid={testid}>
      {options.map((option, position) => {
        const checked = option.value === value
        return (
          <button
            key={String(option.value)}
            ref={(element) => {
              refs.current[position] = element
            }}
            type="button"
            role="radio"
            aria-checked={checked}
            disabled={disabled}
            tabIndex={checked || (index === -1 && position === 0) ? 0 : -1}
            onClick={() => !disabled && onChange(option.value)}
            onKeyDown={(event) => move(event, position)}
            data-value={String(option.value)}
            data-testid={`${testid}-opsion`}
            title={option.hint || undefined}
            className={[
              'relative flex min-w-0 items-start gap-2.5 rounded-item px-3.5 py-2.5 text-left transition-colors',
              'focus-visible:ring-[3px] focus-visible:ring-primary/35 focus-visible:outline-none',
              checked ? 'border-2 border-primary bg-primary-tint/60' : 'border border-line bg-surface',
              disabled ? 'cursor-default' : checked ? '' : 'hover:border-line-strong hover:bg-sunken',
              disabled && !checked ? 'opacity-60' : '',
            ].join(' ')}
          >
            <span
              className={`mt-0.5 flex h-[18px] w-[18px] shrink-0 items-center justify-center rounded-full border-2 ${checked ? 'border-primary bg-primary text-white' : 'border-line-strong'}`}
              aria-hidden="true"
            >
              {checked && <Check size={11} strokeWidth={3.5} />}
            </span>
            <span className="flex min-w-0 flex-1 flex-col gap-0.5">
              <span className="flex flex-wrap items-center gap-1.5">
                <span className="text-meta font-semibold text-ink">{option.label}</span>
                {option.badge}
              </span>
              {option.hint && <span className="line-clamp-1 text-caption text-ink-2">{option.hint}</span>}
            </span>
          </button>
        )
      })}
    </div>
  )
}

function Step({ number, title, children }) {
  return (
    <div className="flex flex-col gap-2.5">
      <h3 className="flex items-center gap-2 text-meta font-bold text-ink">
        <span className="flex h-5 w-5 items-center justify-center rounded-full bg-primary-tint text-caption font-bold text-primary" aria-hidden="true">
          {number}
        </span>
        {title}
      </h3>
      {children}
    </div>
  )
}

export default function LlojiMiratimi({
  pv, form, options, editable, invalid, label, set, setMany, textField, Toggle, deviation, setOtherReason,
  inspectionType, openDocument, onSave, saving, dirty,
}) {
  const { t } = useTranslation()
  const disabled = !editable
  const status = typeBoxStatus(form)
  const suggestion = pv.lloji_sugjeruar
  const types = options.llojet_inspektimit.filter((type) => type.aktiv !== false || String(type.id) === form.lloji_inspektimit_id)
  // the saved type may be inactive by now: it still shows as chosen
  if (pv.lloji_inspektimit && !types.some((type) => type.id === pv.lloji_inspektimit.id)) types.push(pv.lloji_inspektimit)
  const suggestedBadge = (
    <span className="inline-flex items-center gap-1 rounded-pill bg-primary-tint px-2 py-0.5 text-micro font-bold text-primary" data-testid="lloji-sugjeruar">
      <Sparkles size={11} aria-hidden="true" />
      {t('procesverbal.typeBox.suggested')}
    </span>
  )
  const typeOptions = types.map((type) => ({
    value: String(type.id),
    label: type.titulli,
    hint: type.pershkrimi,
    badge: suggestion?.id === type.id ? suggestedBadge : null,
  }))
  const approvalOptions = [
    { value: true, label: t('procesverbal.withApproval'), hint: t('procesverbal.typeBox.withHint') },
    { value: false, label: t('procesverbal.withoutApproval'), hint: t('procesverbal.typeBox.withoutHint') },
  ]
  const suggestedType = suggestion ? types.find((type) => type.id === suggestion.id) : null

  return (
    <Card data-testid="seksioni-lloji" data-state={status.key} aria-labelledby="seksioni-lloji-titulli">
      <div className="flex flex-wrap items-center gap-2">
        <h2 id="seksioni-lloji-titulli" className="text-card-title font-bold text-ink">{t('procesverbal.sections.type')}</h2>
        <span data-testid="lloji-statusi" data-status={status.key}>
          <Pill tone={status.tone}>{t(`procesverbal.typeBox.status.${status.key}`)}</Pill>
        </span>
        {disabled && (
          <span className="inline-flex items-center gap-1 rounded-pill border border-line px-2 py-0.5 text-caption font-semibold text-ink-2" data-testid="lloji-vetem-lexim">
            <Lock size={12} aria-hidden="true" />
            {t('procesverbal.typeBox.readOnly')}
          </span>
        )}
        <div className="flex-1" />
        <span className="text-caption text-ink-2">{t('procesverbal.page', { page: 1 })}</span>
      </div>
      <p className="-mt-1 text-meta text-ink-2">{disabled ? t('procesverbal.typeBox.helpReadOnly') : t('procesverbal.typeBox.help')}</p>

      <Step number={1} title={label('lloji_inspektimit_id')}>
        <CardChoice
          id="pv-lloji_inspektimit"
          testid="lloji"
          label={label('lloji_inspektimit_id')}
          value={form.lloji_inspektimit_id}
          options={typeOptions}
          onChange={set('lloji_inspektimit_id')}
          disabled={disabled}
        />
        {invalid('lloji_inspektimit_id') && <p className="text-meta font-medium text-danger">{t('procesverbal.required')}</p>}
        {suggestedType && (
          <p className="flex items-start gap-1.5 text-caption text-ink-2" data-testid="lloji-arsyeja">
            <Sparkles size={13} className="mt-px shrink-0 text-primary" aria-hidden="true" />
            <span>
              {t(`procesverbal.typeBox.reason.${suggestion.arsyeja}`, { type: suggestedType.titulli, numri: pv.numri_gjurmimit })}
            </span>
          </p>
        )}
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
      </Step>

      <Step number={2} title={t('procesverbal.typeBox.approval')}>
        <CardChoice
          id="pv-me_miratim"
          testid="miratimi"
          label={t('procesverbal.typeBox.approval')}
          value={form.me_miratim}
          options={approvalOptions}
          onChange={set('me_miratim')}
          disabled={disabled}
        />
        {!form.me_miratim && textField('arsyeja_pa_miratim', { area: true })}
      </Step>

      <Step number={3} title={t('procesverbal.typeBox.circumstances')}>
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
      </Step>

      {editable && (
        <div className="flex flex-wrap items-center justify-end gap-3 border-t border-line pt-3">
          <span className="text-caption text-ink-2" aria-live="polite" data-testid="lloji-ruajtja">
            {saving ? t('procesverbal.saving') : dirty ? t('procesverbal.unsaved') : t('procesverbal.typeBox.saved')}
          </span>
          <Button size="sm" onClick={onSave} disabled={saving || !dirty} data-testid="ruaj-llojin">
            <Save size={15} aria-hidden="true" />
            {t('procesverbal.typeBox.save')}
          </Button>
        </div>
      )}
    </Card>
  )
}
