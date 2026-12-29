import { Children, cloneElement, isValidElement, useEffect, useId, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { X as XIcon } from 'lucide-react'
import { Link } from 'react-router-dom'
import { TABLE } from './table'

/* Small building blocks that follow the design specification (section 6). */

const BUTTON_VARIANTS = {
  primary: 'bg-primary text-white hover:bg-primary-hover',
  secondary: 'bg-surface border border-line text-ink-2 hover:bg-sunken hover:border-line-strong',
  destructive: 'bg-surface border border-danger text-danger hover:bg-danger-bg',
  danger: 'bg-danger text-white hover:bg-danger/90',
  soft: 'bg-page border border-line text-primary hover:bg-neutral-tint',
  // STEP 42: a clear secondary action in the brand colour (a teal outline), e.g. "Tabela përmbledhëse", "Printo"
  outline: 'bg-surface border-2 border-primary text-primary hover:bg-primary-tint focus-visible:ring-[3px] focus-visible:ring-primary/30 focus-visible:outline-none',
}

const BUTTON_SIZES = {
  sm: 'text-meta px-4 py-[9px] rounded-sm',
  md: 'text-body px-4 py-3 rounded-btn',
  lg: 'text-body-lg px-6 py-[13px] rounded-btn-lg',
}

/** Button, or a router link styled as a button when `to` is given. */
export function Button({ variant = 'primary', size = 'md', to, className = '', ...props }) {
  const classes = [
    'inline-flex items-center justify-center gap-2 font-semibold leading-none whitespace-nowrap',
    'transition-colors disabled:cursor-not-allowed disabled:opacity-50',
    BUTTON_VARIANTS[variant],
    BUTTON_SIZES[size],
    className,
  ].join(' ')

  if (to) {
    return <Link to={to} className={classes} {...props} />
  }
  return <button type="button" className={classes} {...props} />
}

export function Card({ className = '', children, ...props }) {
  return (
    <div className={`flex flex-col gap-3 rounded-card border border-line bg-surface px-5 py-4 ${className}`} {...props}>
      {children}
    </div>
  )
}

/** STEP 41: one item of a list — a request, a procesverbal, a decision: a 2px outline in the app's teal (the
    --color-edge token; its own dark-mode value), stronger on hover / keyboard focus. Status stays in the badges;
    `error` (a red outline) only for an item in error. */
export function ItemCard({ as: Tag = 'div', error = false, className = '', children, ...props }) {
  const edge = error
    ? 'border-danger'
    : 'border-edge hover:border-edge-strong focus-within:border-edge-strong'
  return (
    <Tag data-card="item" className={`rounded-card border-2 bg-surface transition-colors ${edge} ${className}`} {...props}>
      {children}
    </Tag>
  )
}

const PILL_TONES = {
  teal: 'bg-primary-tint text-primary',
  amber: 'bg-warning-bg text-warning',
  red: 'bg-danger-bg text-danger',
  green: 'bg-success-bg text-success',
  neutral: 'bg-neutral-tint text-ink-2',
}

export function Pill({ tone = 'neutral', children }) {
  return (
    <span className={`inline-flex items-center justify-center rounded-pill px-2.5 py-1 text-caption font-semibold ${PILL_TONES[tone]}`}>
      {children}
    </span>
  )
}

/** The coat of arms (stema), used as the logo everywhere. `className` sets its height. */
export function Stema({ className = 'h-9' }) {
  const { t } = useTranslation()
  return <img src="/stema.svg" alt={t('common.coatOfArms')} className={`w-auto shrink-0 ${className}`} />
}

/** Form field: label above the control, optional hint or error below. */
/* The controls a Field links its label to by itself when it is given no htmlFor (STEP 37, axe "label":
   a label without htmlFor named nothing, so a screen reader read the field without its name). */
const CONTROLS = new Set(['input', 'select', 'textarea'])

export function Field({ label, optional, required, error, hint, htmlFor, children }) {
  const { t } = useTranslation()
  const auto = useId()
  const only = Children.count(children) === 1 && isValidElement(children) ? children : null
  const linkable = !htmlFor && only && !only.props.id && (CONTROLS.has(only.type) || [Input, Select, Textarea].includes(only.type))
  const target = htmlFor ?? (linkable ? auto : undefined)
  return (
    <div className="flex flex-col gap-[7px]">
      <label htmlFor={target} className="text-meta font-semibold text-ink">
        {label}
        {required && <span className="text-danger"> *</span>}
        {optional && <span className="font-normal text-ink-2"> {t('common.optional')}</span>}
      </label>
      {linkable ? cloneElement(only, { id: auto }) : children}
      {error && <p className="text-caption font-medium text-danger">{error}</p>}
      {!error && hint && <p className="text-caption text-ink-2">{hint}</p>}
    </div>
  )
}

const CONTROL =
  'w-full rounded-btn border border-line bg-sunken px-3.5 py-3 text-body text-ink outline-none ' +
  'placeholder:text-ink-3 focus:border-primary focus:bg-surface focus:ring-[3px] focus:ring-primary/15 ' +
  'disabled:bg-neutral-tint disabled:text-ink-3'

export function Input({ invalid, className = '', ...props }) {
  return <input className={`${CONTROL} ${invalid ? 'border-danger' : ''} ${className}`} aria-invalid={invalid || undefined} {...props} />
}

export function Textarea({ invalid, className = '', ...props }) {
  return <textarea className={`${CONTROL} h-[120px] resize-y ${invalid ? 'border-danger' : ''} ${className}`} aria-invalid={invalid || undefined} {...props} />
}

export function Select({ invalid, className = '', children, ...props }) {
  return (
    <select className={`${CONTROL} ${invalid ? 'border-danger' : ''} ${className}`} aria-invalid={invalid || undefined} {...props}>
      {children}
    </select>
  )
}

const ALERT_TONES = {
  red: 'bg-danger-bg text-danger',
  amber: 'bg-warning-bg text-warning',
  green: 'bg-success-bg text-success',
  teal: 'bg-primary-tint text-primary',
}

const DOT_TONES = {
  red: 'bg-danger',
  amber: 'bg-warning',
  green: 'bg-success',
  teal: 'bg-primary',
}

/** Banner with a status dot (spec 6.7), used for form errors and confirmations. */
export function Alert({ tone = 'red', onClose, children }) {
  const { t } = useTranslation()
  return (
    <div role={tone === 'red' ? 'alert' : 'status'} className={`flex items-start gap-2 rounded-sm px-3 py-[9px] ${ALERT_TONES[tone]}`}>
      <span className={`mt-[5px] h-[7px] w-[7px] shrink-0 rounded-full ${DOT_TONES[tone]}`} />
      <span className="flex-1 text-meta leading-[17px] font-medium">{children}</span>
      {onClose && (
        <button type="button" onClick={onClose} aria-label={t('common.close')} className="-my-0.5 px-1 text-body leading-none opacity-70 hover:opacity-100">
          ×
        </button>
      )}
    </div>
  )
}

/** Icon-only button (STEP 27): aria-label + a tooltip shown on hover AND on keyboard focus. */
/** An icon button with its name as a tooltip. align="end": the tooltip ends at the button's right edge — for
    a button at the right edge of the screen, where a centred tooltip would stick out, make the page scroll
    sideways and move everything under the pointer (STEP 37). */
export function IconButton({ label, className = '', align = 'center', children, ...props }) {
  const place = align === 'end' ? 'right-0' : 'left-1/2 -translate-x-1/2'
  return (
    <span className="group/tip relative inline-flex">
      <button type="button" aria-label={label} className={`rounded-sm p-1.5 text-ink-2 hover:bg-neutral-tint hover:text-ink ${className}`} {...props}>
        {children}
      </button>
      <span
        role="tooltip"
        className={`pointer-events-none absolute top-full ${place} z-40 mt-1 hidden rounded-sm bg-ink px-2 py-1 text-caption font-medium whitespace-nowrap text-white group-focus-within/tip:block group-hover/tip:block`}
      >
        {label}
      </span>
    </span>
  )
}

/** STEP 42: the frame of a small table that may scroll sideways (TABLE.scroll). While it scrolls it is a named
    region the keyboard can reach (axe scrollable-region-focusable); while it fits, it is no extra tab stop. */
export function ScrollX({ label, className = '', children, ...props }) {
  const frame = useRef(null)
  const [scrolls, setScrolls] = useState(false)
  useEffect(() => {
    const element = frame.current
    if (!element || typeof ResizeObserver === 'undefined') return undefined
    const check = () => setScrolls(element.scrollWidth > element.clientWidth + 1)
    check()
    const observer = new ResizeObserver(check)
    observer.observe(element)
    if (element.firstElementChild) observer.observe(element.firstElementChild)
    return () => observer.disconnect()
  }, [])
  return (
    <div
      ref={frame}
      role={scrolls ? 'region' : undefined}
      aria-label={scrolls ? label : undefined}
      tabIndex={scrolls ? 0 : undefined}
      data-scrolls={scrolls || undefined}
      className={`${TABLE.scroll} focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary ${className}`}
      {...props}
    >
      {children}
    </div>
  )
}

/** An empty list (STEP 27): what is missing + what to do, and an optional action. */
/** The scrolling frame of a data table (TABLE.frame, sticky header): a named region the keyboard can reach,
    so a table without buttons can still be scrolled with the arrow keys (STEP 37, axe
    scrollable-region-focusable). `label`: what the table is, e.g. the page title. */
export function TableFrame({ label, className = '', children, ...props }) {
  return (
    <div
      role="region"
      tabIndex={0}
      aria-label={label}
      className={`${TABLE.frame} focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary ${className}`}
      {...props}
    >
      {children}
    </div>
  )
}

export function EmptyState({ icon: Icon, title, hint, action, testid }) {
  return (
    <div className="flex flex-col items-center gap-1.5 rounded-item border border-dashed border-line-strong bg-sunken px-5 py-5 text-center" data-testid={testid ?? 'empty-state'}>
      {Icon && (
        <span className="flex h-9 w-9 items-center justify-center rounded-full bg-neutral-tint text-ink-2">
          <Icon size={18} aria-hidden="true" />
        </span>
      )}
      <p className="text-body font-semibold text-ink">{title}</p>
      {hint && <p className="max-w-[440px] text-meta text-ink-2">{hint}</p>}
      {action}
    </div>
  )
}

/** Loading placeholder (STEP 27). */
export function Loading({ className = '' }) {
  const { t } = useTranslation()
  return (
    <div className={`flex items-center gap-2.5 py-2 text-meta text-ink-2 ${className}`} aria-busy="true" role="status">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-line border-t-primary" aria-hidden="true" />
      {t('common.loading')}
    </div>
  )
}

/** "Are you sure?" (STEP 27), replacing the browser's window.confirm. The confirm button gets the
    focus; Esc or a click outside cancels. `tone="danger"` for deleting / cancelling. */
export function ConfirmDialog({ title, text, confirmLabel, tone = 'danger', busy, onConfirm, onClose }) {
  const { t } = useTranslation()
  return (
    <div
      className="fixed inset-0 z-40 flex items-center justify-center bg-ink/40 px-4"
      onMouseDown={onClose}
      onKeyDown={(event) => event.key === 'Escape' && onClose()}
    >
      <div
        role="alertdialog"
        aria-modal="true"
        aria-label={title}
        data-testid="confirm-dialog"
        onMouseDown={(event) => event.stopPropagation()}
        className="flex w-full max-w-[440px] flex-col gap-3 rounded-card border border-line bg-surface px-5 py-[18px] shadow-xl"
      >
        <h2 className="text-card-title font-bold text-ink">{title}</h2>
        {text && <p className="text-body text-ink-2">{text}</p>}
        <div className="mt-1 flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose} data-testid="confirm-cancel">
            {t('common.cancel')}
          </Button>
          <Button
            variant={tone === 'danger' ? 'danger' : 'primary'}
            onClick={onConfirm}
            disabled={busy}
            autoFocus
            data-testid="confirm-ok"
          >
            {busy ? t('common.saving') : confirmLabel}
          </Button>
        </div>
      </div>
    </div>
  )
}

/** STEP 42: a dialog for a choice that may be dropped — "Anulo", Esc or a click outside closes it and nothing is
    changed. The first control inside gets the focus; on closing, the focus goes back where it was (the button
    that opened it). Rendered where it is used (no portal), so it belongs to its card for tests and screen
    readers alike. */
export function Modal({ title, description, onClose, children, testid = 'modal', width = 'max-w-[460px]' }) {
  const titleId = useId()
  const descriptionId = useId()
  const box = useRef(null)
  useEffect(() => {
    const opener = document.activeElement
    // the first choice inside (never the ×, which is no tab stop: its tooltip would pop up at once)
    const first = box.current?.querySelector(':is(input, button, select, textarea, [tabindex="0"]):not([disabled]):not([tabindex="-1"])')
    first?.focus()
    return () => {
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus()
    }
  }, [])
  return (
    <div
      className="fixed inset-0 z-40 flex items-center justify-center bg-ink/40 px-4"
      onMouseDown={onClose}
      onKeyDown={(event) => {
        if (event.key === 'Escape') {
          event.stopPropagation()
          onClose()
        }
      }}
      data-testid={`${testid}-sfondi`}
    >
      <div
        ref={box}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={description ? descriptionId : undefined}
        data-testid={testid}
        onMouseDown={(event) => event.stopPropagation()}
        className={`flex max-h-[calc(100dvh-32px)] w-full ${width} flex-col gap-3 overflow-y-auto rounded-card border border-line bg-surface px-5 py-[18px] shadow-xl`}
      >
        <div className="flex items-start gap-2">
          <div className="flex min-w-0 flex-1 flex-col gap-1">
            <h2 id={titleId} className="text-card-title font-bold text-ink">{title}</h2>
            {description && <p id={descriptionId} className="text-meta text-ink-2">{description}</p>}
          </div>
          <CloseButton onClose={onClose} />
        </div>
        {children}
      </div>
    </div>
  )
}

function CloseButton({ onClose }) {
  const { t } = useTranslation()
  return (
    <IconButton label={t('common.close')} onClick={onClose} align="end" tabIndex={-1} data-testid="modal-mbyll">
      <XIcon size={18} />
    </IconButton>
  )
}

/** useConfirm(): `ask({title, text, confirmLabel}).then(ok => …)` + the dialog element to render. */
// eslint-disable-next-line react-refresh/only-export-components
export function useConfirm() {
  const [request, setRequest] = useState(null)
  const ask = (options) => new Promise((resolve) => setRequest({ ...options, resolve }))
  const finish = (ok) => {
    request?.resolve(ok)
    setRequest(null)
  }
  const dialog = request ? (
    <ConfirmDialog {...request} onConfirm={() => finish(true)} onClose={() => finish(false)} />
  ) : null
  return [ask, dialog]
}

/** Dialog asking for a free-text reason / note (cancel, request, refuse).
    `required` blocks an empty text; onConfirm(text) is awaited by the caller. */
export function ReasonDialog({ title, label, hint, confirmLabel, required = true, busy, error, onConfirm, onClose }) {
  const { t } = useTranslation()
  const [text, setText] = useState('')
  return (
    <div className="fixed inset-0 z-30 flex items-center justify-center bg-ink/40 px-4" onMouseDown={onClose}>
      <form
        role="dialog"
        aria-modal="true"
        aria-label={title}
        data-testid="dialog"
        onMouseDown={(event) => event.stopPropagation()}
        onSubmit={(event) => {
          event.preventDefault()
          onConfirm(text.trim())
        }}
        className="flex w-full max-w-[480px] flex-col gap-3.5 rounded-card border border-line bg-surface px-5 py-[18px] shadow-xl"
      >
        <h2 className="text-card-title font-bold text-ink">{title}</h2>
        {error && <Alert>{error}</Alert>}
        <Field label={label} htmlFor="arsyeja" hint={hint} required={required}>
          <Textarea id="arsyeja" value={text} onChange={(event) => setText(event.target.value)} maxLength={2000} autoFocus />
        </Field>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" variant="destructive" disabled={busy || (required && !text.trim())}>
            {busy ? t('common.saving') : confirmLabel}
          </Button>
        </div>
      </form>
    </div>
  )
}
