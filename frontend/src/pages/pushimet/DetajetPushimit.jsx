import { X } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { shortDate } from '../caktimi/helpers'
import { addDays, leaveStatus } from './calendar'
import ReturnForm from './ReturnForm'
import { noteText, STATUS, statusText } from './style'

/* The leave's details (STEP 29): a drawer from the right (a full-screen sheet on a phone), and the
   list of a crowded day ("+N të tjerë"). Esc or × closes them. */

/** "Në pushim", "Pritet kthimi — 2 ditë vonesë", … with its icon. */
export function StatusBadge({ leave, today }) {
  const { t } = useTranslation()
  const status = leaveStatus(leave, today)
  const { Icon, badge } = STATUS[status]
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-pill px-2.5 py-1 text-caption font-semibold ${badge}`}
      data-testid="statusi"
      data-status={status}
    >
      <Icon size={13} strokeWidth={2.4} aria-hidden="true" />
      {statusText(t, leave, today)}
    </span>
  )
}

function lastDay(leave) {
  const before = addDays(leave.data_parashikuar_kthimit, -1)
  return before < leave.data_fillimit ? leave.data_fillimit : before
}

function useEscape(onClose) {
  useEffect(() => {
    const onKey = (event) => event.key === 'Escape' && onClose()
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [onClose])
}

function Row({ field, label, children }) {
  return (
    <div className="flex flex-col gap-0.5 border-b border-line py-2.5 last:border-b-0" data-field={field}>
      <dt className="text-eyebrow font-semibold text-ink-2 uppercase">{label}</dt>
      <dd className="text-body text-ink">{children}</dd>
    </div>
  )
}

function CloseButton({ onClose }) {
  const { t } = useTranslation()
  return (
    <button
      type="button"
      onClick={onClose}
      aria-label={t('calendar.close')}
      title={t('calendar.close')}
      data-testid="mbyll"
      className="rounded-sm p-1.5 text-ink-2 hover:bg-page hover:text-ink"
    >
      <X size={18} />
    </button>
  )
}

/** `canRecord`: the director, who may record the return of an open leave. */
export function LeaveDrawer({ leave, today, canRecord, onReturned, onClose }) {
  const { t } = useTranslation()
  const panel = useRef(null)
  useEscape(onClose)
  useEffect(() => {
    panel.current?.focus()
  }, [leave.id])

  const note = noteText(t, leave)
  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-ink/40" onMouseDown={onClose}>
      <aside
        ref={panel}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-label={t('calendar.details')}
        data-testid="pushimi-detajet"
        data-id={leave.id}
        onMouseDown={(event) => event.stopPropagation()}
        className="flex h-full w-full flex-col gap-4 overflow-y-auto bg-white px-5 py-5 shadow-xl outline-none sm:w-[420px]"
      >
        <div className="flex items-start gap-3">
          <div className="flex min-w-0 flex-1 flex-col gap-1.5">
            <span className="text-eyebrow font-semibold text-ink-2 uppercase">{t('calendar.details')}</span>
            <h2 className="text-card-title font-bold text-ink" data-field="inspektori">
              {leave.inspektori}
            </h2>
            <div>
              <StatusBadge leave={leave} today={today} />
            </div>
          </div>
          <CloseButton onClose={onClose} />
        </div>

        <dl className="flex flex-col">
          <Row field="lloji" label={t('leave.type')}>
            {t(`leaveTypes.${leave.lloji}`)}
          </Row>
          <Row field="periudha" label={t('calendar.period')}>
            {/* the days away: the start .. the day before the planned return (the first day back) */}
            {shortDate(leave.data_fillimit)} – {shortDate(lastDay(leave))}
          </Row>
          <Row field="kthimi-planifikuar" label={t('calendar.plannedReturn')}>
            {shortDate(leave.data_parashikuar_kthimit)}
          </Row>
          <Row field="kthimi-real" label={t('calendar.actualReturn')}>
            {leave.data_reale_kthimit ? shortDate(leave.data_reale_kthimit) : <span className="text-ink-2">{t('calendar.notYet')}</span>}
          </Row>
          {note && (
            <Row field="verejtja" label={t('calendar.note')}>
              {note}
            </Row>
          )}
          <Row field="regjistruar-nga" label={t('calendar.registeredBy')}>
            {leave.regjistruar_nga ?? '—'}
          </Row>
        </dl>

        {canRecord && !leave.data_reale_kthimit && (
          <section className="flex flex-col gap-3 rounded-card border border-line bg-sunken px-4 py-4">
            <h3 className="text-body font-bold text-ink">{t('leave.recordReturn')}</h3>
            <ReturnForm key={leave.id} leave={leave} onSaved={onReturned} />
          </section>
        )}
      </aside>
    </div>
  )
}

/** The leaves of one day, behind "+N të tjerë". */
export function DayList({ day, leaves, today, onOpen, onClose }) {
  const { t } = useTranslation()
  useEscape(onClose)
  return (
    <div className="fixed inset-0 z-40 flex items-center justify-center bg-ink/40 px-4" onMouseDown={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label={t('calendar.dayList', { date: shortDate(day) })}
        data-testid="dita-lista"
        data-date={day}
        onMouseDown={(event) => event.stopPropagation()}
        className="flex max-h-[80vh] w-full max-w-[440px] flex-col gap-3 overflow-y-auto rounded-card border border-line bg-white px-5 py-[18px] shadow-xl"
      >
        <div className="flex items-center gap-3">
          <h2 className="flex-1 text-card-title font-bold text-ink">{t('calendar.dayList', { date: shortDate(day) })}</h2>
          <CloseButton onClose={onClose} />
        </div>
        <ul className="flex flex-col gap-2">
          {leaves.map((leave) => (
            <li key={leave.id}>
              <button
                type="button"
                onClick={() => onOpen(leave)}
                data-id={leave.id}
                className="flex w-full items-center gap-3 rounded-item border border-line px-3 py-2.5 text-left hover:border-line-strong hover:bg-sunken"
              >
                <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <span className="text-body font-semibold text-ink">{leave.inspektori}</span>
                  <span className="text-caption text-ink-2">
                    {t(`leaveTypes.${leave.lloji}`)} · {t('calendar.plannedReturn')} {shortDate(leave.data_parashikuar_kthimit)}
                  </span>
                </span>
                <StatusBadge leave={leave} today={today} />
              </button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
