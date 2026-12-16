import { ArrowLeft, ChevronRight } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { useBack } from '../nav/back'

/* STEP 27: the same header on every page — "← Kthehu" (top-left), the breadcrumb under it,
   the title and one sentence on what the page is for; an optional primary action on the right. */

const BACK_TONES = {
  light: 'border-line-strong bg-white text-primary hover:border-primary hover:bg-primary-tint focus-visible:ring-primary/30',
  dark: 'border-white/20 bg-white/5 text-teal-300 hover:border-teal-300/60 hover:bg-white/10 focus-visible:ring-teal-300/40',
}

/** "← Kthehu" (an outlined pill, 40px tall): the previous page, or `parent` when the page was
    opened by a direct link. tone="dark" for the login page. */
export function BackButton({ parent, tone = 'light' }) {
  const { t } = useTranslation()
  const back = useBack(parent)
  return (
    <button
      type="button"
      onClick={back}
      aria-label={t('nav.back')}
      data-testid="kthehu"
      className={`inline-flex min-h-10 w-fit items-center gap-2 rounded-pill border py-2 pr-4 pl-3 text-body leading-none font-semibold transition-colors focus-visible:ring-[3px] focus-visible:outline-none ${BACK_TONES[tone]}`}
    >
      <ArrowLeft size={20} aria-hidden="true" />
      {t('nav.back')}
    </button>
  )
}

/** Crumbs: [{ key | text, to? }] — every crumb but the last is a link. */
export function Breadcrumb({ crumbs }) {
  const { t } = useTranslation()
  if (!crumbs?.length) return null
  return (
    <nav aria-label={t('nav.breadcrumb')} data-testid="breadcrumb">
      <ol className="flex flex-wrap items-center gap-1 text-caption text-ink-2">
        {crumbs.map((crumb, index) => {
          const label = crumb.text ?? t(crumb.key)
          const last = index === crumbs.length - 1
          return (
            <li key={`${index}-${label}`} className="flex items-center gap-1">
              {index > 0 && <ChevronRight size={12} aria-hidden="true" className="text-ink-2" />}
              {!last && crumb.to ? (
                <Link to={crumb.to} className="rounded-sm font-medium hover:text-primary hover:underline focus-visible:ring-[3px] focus-visible:ring-primary/30 focus-visible:outline-none">
                  {label}
                </Link>
              ) : (
                <span aria-current={last ? 'page' : undefined} className={last ? 'font-semibold text-ink' : ''}>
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

/** The back button with the breadcrumb under it: the same spacing on every page. */
export function BackTrail({ parent, crumbs }) {
  return (
    <div className="flex flex-col gap-3">
      {parent && <BackButton parent={parent} />}
      <Breadcrumb crumbs={crumbs} />
    </div>
  )
}

export default function PageHeader({ title, subtitle, back, crumbs, actions }) {
  return (
    <div className="flex flex-col gap-1.5" data-testid="page-header">
      <BackTrail parent={back} crumbs={crumbs} />
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          <h1 className="text-page-title font-bold text-ink">{title}</h1>
          {subtitle && <p className="text-meta text-ink-2">{subtitle}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
    </div>
  )
}
