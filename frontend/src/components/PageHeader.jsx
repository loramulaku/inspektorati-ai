import { ArrowLeft, ChevronRight } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { useBack } from '../nav/back'

/* STEP 27 gave every page "← Kthehu", a breadcrumb, a title and one sentence on what the page is
   for. STEP 34 moved "←" and the breadcrumb into the top bar (HeaderTrail), on one compact line,
   so the page itself starts with its title. */

const BACK_TONES = {
  light: 'border-line bg-surface text-ink-2 hover:border-primary hover:bg-primary-tint hover:text-primary focus-visible:ring-primary/30',
  dark: 'border-white/20 bg-white/5 text-slate-200 hover:border-teal-300/60 hover:bg-white/10 hover:text-teal-300 focus-visible:ring-teal-300/40',
}

/** "←" (a 36px icon button, "Kthehu" as its name and tooltip): the previous page, or `parent`
    when the page was opened by a direct link. tone="dark" for the login page. */
export function BackButton({ parent, tone = 'light' }) {
  const { t } = useTranslation()
  const back = useBack(parent)
  return (
    <button
      type="button"
      onClick={back}
      aria-label={t('nav.back')}
      title={t('nav.back')}
      data-testid="kthehu"
      className={`inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-sm border transition-colors focus-visible:ring-[3px] focus-visible:outline-none ${BACK_TONES[tone]}`}
    >
      <ArrowLeft size={18} aria-hidden="true" />
    </button>
  )
}

/** Crumbs: [{ key | text, to? }] — every crumb but the last is a link. One line; on a phone only
    the last two crumbs are shown, each cut with "…" (the whole trail is the tooltip). */
export function Breadcrumb({ crumbs }) {
  const { t } = useTranslation()
  if (!crumbs?.length) return null
  const labels = crumbs.map((crumb) => crumb.text ?? t(crumb.key))
  return (
    <nav aria-label={t('nav.breadcrumb')} title={labels.join(' › ')} data-testid="breadcrumb" className="min-w-0">
      <ol className="flex min-w-0 flex-nowrap items-center gap-1 text-meta text-ink-2">
        {crumbs.map((crumb, index) => {
          const label = labels[index]
          const last = index === crumbs.length - 1
          const phoneHidden = index < crumbs.length - 2 ? 'max-sm:hidden' : ''
          return (
            <li key={`${index}-${label}`} className={`flex min-w-0 items-center gap-1 ${phoneHidden}`} data-crumb={index}>
              {index > 0 && (
                <ChevronRight size={13} aria-hidden="true" className={`shrink-0 text-ink-3 ${index === crumbs.length - 2 ? 'max-sm:hidden' : ''}`} />
              )}
              {!last && crumb.to ? (
                <Link to={crumb.to} className="truncate rounded-sm font-medium hover:text-primary hover:underline focus-visible:ring-[3px] focus-visible:ring-primary/30 focus-visible:outline-none">
                  {label}
                </Link>
              ) : (
                <span aria-current={last ? 'page' : undefined} className={`truncate ${last ? 'font-semibold text-ink' : ''}`}>
                  {label}
                </span>
              )}
            </li>
          )
        })}
      </ol>
    </nav>
  )
}

/** The left part of a top bar: "←" (when the page has a parent) and the breadcrumb, one line. */
export function HeaderTrail({ parent, crumbs, tone }) {
  if (!parent && !crumbs?.length) return null
  return (
    <div className="flex min-w-0 flex-1 items-center gap-2.5" data-testid="header-trail">
      {parent && <BackButton parent={parent} tone={tone} />}
      <Breadcrumb crumbs={crumbs} />
    </div>
  )
}

/** The top of a page: its title, one line on what it is for, and optional actions on the right.
    The title keeps at least 16rem: on a phone the actions move under it instead of squeezing it into a
    column one word wide (STEP 36). */
export default function PageHeader({ title, subtitle, actions }) {
  return (
    <div className="flex flex-wrap items-end gap-x-3 gap-y-2" data-testid="page-header">
      <div className="flex min-w-0 flex-[1_1_16rem] flex-col gap-0.5">
        <h1 className="text-page-title font-bold text-ink">{title}</h1>
        {subtitle && <p className="text-meta text-ink-2">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  )
}
