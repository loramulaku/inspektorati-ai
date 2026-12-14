import { ArrowLeft, ChevronRight } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { useBack } from '../nav/back'

/* STEP 27: the same header on every page — "← Kthehu" (top-left), the breadcrumb under it,
   the title and one sentence on what the page is for; an optional primary action on the right. */

/** "← Kthehu": the previous page, or `parent` when the page was opened by a direct link. */
export function BackButton({ parent, label, className = 'text-primary hover:text-primary-hover' }) {
  const { t } = useTranslation()
  const back = useBack(parent)
  return (
    <button
      type="button"
      onClick={back}
      data-testid="kthehu"
      className={`-ml-1 inline-flex w-fit items-center gap-1.5 rounded-sm px-1 py-0.5 text-meta font-semibold hover:underline focus-visible:ring-[3px] focus-visible:ring-primary/30 focus-visible:outline-none ${className}`}
    >
      <ArrowLeft size={15} aria-hidden="true" />
      {label ?? t('nav.back')}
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

export default function PageHeader({ title, subtitle, back, crumbs, actions }) {
  return (
    <div className="flex flex-col gap-1.5" data-testid="page-header">
      {back && <BackButton parent={back} />}
      <Breadcrumb crumbs={crumbs} />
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
