import { AlertTriangle, Check, CircleDashed, CircleDot } from 'lucide-react'
import { autoLateDays, lateDays, leaveStatus } from './calendar'

/* How each leave status looks (STEP 29): always an icon + a text, never a colour alone. The colours
   are the design system's status tokens (amber = warning, green = success, red = danger) and the
   navy ink for a planned leave. */

export const STATUS = {
  onLeave: {
    Icon: CircleDot,
    bar: 'border-warning/45 bg-warning-bg text-warning',
    badge: 'bg-warning-bg text-warning',
  },
  overdue: {
    Icon: AlertTriangle,
    bar: 'border-warning/45 bg-warning-bg text-warning',
    badge: 'bg-warning-bg text-warning',
  },
  returned: {
    Icon: Check,
    bar: 'border-success/40 bg-success-bg text-success',
    badge: 'bg-success-bg text-success',
  },
  late: {
    Icon: AlertTriangle,
    bar: 'border-danger/40 bg-danger-bg text-danger',
    badge: 'bg-danger-bg text-danger',
  },
  planned: {
    Icon: CircleDashed,
    bar: 'border-dashed border-sidebar/45 bg-surface text-ink',
    badge: 'border border-dashed border-sidebar/45 bg-surface text-ink',
  },
}

/** "Në pushim", "Pritet kthimi — 2 ditë vonesë", "U kthye me vonesë", … */
/** The note: the automatic "Kthim me vonesë: N ditë" in the chosen language, a director's own as written. */
export function noteText(t, leave) {
  const days = autoLateDays(leave.verejtje)
  return days === null ? leave.verejtje : t('calendar.lateNote', { count: days })
}

export function statusText(t, leave, today) {
  const status = leaveStatus(leave, today)
  if (status === 'overdue') return t('calendar.overdueDays', { count: lateDays(leave, today) })
  return t(`calendar.status.${status}`)
}

export const STATUS_ORDER = ['onLeave', 'overdue', 'returned', 'late', 'planned']

/** The parts after the planned return: late days (back late) solid red, overdue days striped amber. */
export const EXTRA_PART = {
  late: 'bg-danger text-white',
  overdue: 'bg-[repeating-linear-gradient(135deg,var(--color-warning)_0_6px,#c2690f_6px_12px)] text-white',
}
