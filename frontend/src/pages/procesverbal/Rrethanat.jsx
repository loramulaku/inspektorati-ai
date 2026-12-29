import { Info } from 'lucide-react'
import { useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { CIRCUMSTANCES, circumstanceDetail, refusalChange } from './helpers'

/* "Rrethanat e inspektimit" (STEP 43), inside "Lloji dhe miratimi": each circumstance is one compact row, with its
   question and a small Jo/Po switch. "Jo" is the calm default (neutral); "Po" is the exception and turns the row
   amber, and opens what goes with it right under it: the refusal its description; the other two a note on where
   to write it (they have no field of their own). The saved values are the same as before (true / false). */

/** The small Jo/Po switch: a radiogroup (the same `#pv-<field> button[data-value]` as the form's other toggles);
    one tab stop, the arrow keys move the choice. */
function YesNo({ id, value, onChange, disabled, labelledBy }) {
  const { t } = useTranslation()
  const refs = useRef({})
  const choose = (next) => {
    if (disabled) return
    onChange(next)
    refs.current[String(next)]?.focus()
  }
  const onKeyDown = (event) => {
    if (['ArrowLeft', 'ArrowUp'].includes(event.key)) choose(false)
    else if (['ArrowRight', 'ArrowDown'].includes(event.key)) choose(true)
    else return
    event.preventDefault()
  }
  const option = (next, text) => {
    const checked = value === next
    const tone = checked
      ? next
        ? 'bg-warning text-white shadow-sm'
        : 'bg-surface text-ink shadow-sm ring-1 ring-line'
      : 'text-ink-2 hover:text-ink'
    return (
      <button
        ref={(el) => {
          refs.current[String(next)] = el
        }}
        type="button"
        role="radio"
        aria-checked={checked}
        tabIndex={checked || (value !== true && value !== false && !next) ? 0 : -1}
        disabled={disabled}
        onClick={() => choose(next)}
        data-value={String(next)}
        className={`min-w-[52px] rounded-pill px-3 py-1 text-meta font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary disabled:cursor-not-allowed ${tone}`}
      >
        {text}
      </button>
    )
  }
  return (
    <div
      id={id}
      role="radiogroup"
      aria-labelledby={labelledBy}
      data-toggle={id}
      onKeyDown={onKeyDown}
      className={`inline-flex shrink-0 items-center gap-0.5 rounded-pill border border-line bg-sunken p-0.5 ${disabled ? 'opacity-70' : ''}`}
    >
      {option(false, t('procesverbal.no'))}
      {option(true, t('procesverbal.yes'))}
    </div>
  )
}

export default function Circumstances({ form, disabled, label, set, setMany, textField }) {
  const { t } = useTranslation()
  const detail = (field) => {
    const what = circumstanceDetail(field)
    if (what.field) return textField(what.field, { area: true })
    return (
      <p className="flex items-start gap-1.5 text-meta text-ink-2" data-testid="rrethane-shenim">
        <Info size={14} aria-hidden="true" className="mt-px shrink-0 text-warning" />
        {t(`procesverbal.circumstances.hint.${field}`, { field: label('gjetjet') })}
      </p>
    )
  }
  return (
    <fieldset className="flex min-w-0 flex-col gap-2" data-testid="rrethanat">
      <legend className="mb-2 flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
        <span className="text-body font-semibold text-ink">{t('procesverbal.circumstances.title')}</span>
        <span className="text-meta text-ink-2">{t('procesverbal.circumstances.help')}</span>
      </legend>
      {CIRCUMSTANCES.map((field) => {
        const on = form[field] === true
        return (
          <div
            key={field}
            data-testid="rrethane"
            data-field={field}
            data-on={String(on)}
            className={`rounded-btn border transition-colors ${on ? 'border-warning/50 bg-warning-bg/60' : 'border-line bg-surface'}`}
          >
            <div className="flex items-center justify-between gap-3 px-3.5 py-2">
              <span id={`pv-${field}-pyetja`} className="min-w-0 text-body font-medium text-ink">
                {label(field)}
              </span>
              <YesNo
                id={`pv-${field}`}
                labelledBy={`pv-${field}-pyetja`}
                value={form[field]}
                onChange={field === 'pranimi_refuzuar' ? (value) => setMany(refusalChange(value)) : set(field)}
                disabled={disabled}
              />
            </div>
            {on && (field === 'pranimi_refuzuar' || !disabled) && (
              <div className="border-t border-warning/30 px-3.5 pb-3 pt-2.5" data-testid="rrethane-detaji">
                {detail(field)}
              </div>
            )}
          </div>
        )
      })}
    </fieldset>
  )
}
