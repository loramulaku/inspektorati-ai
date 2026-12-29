import { useTranslation } from 'react-i18next'
import { Link, NavLink } from 'react-router-dom'
import LanguageSwitcher from './LanguageSwitcher'
import { HeaderTrail } from './PageHeader'
import { Stema } from './ui'

const LINKS = [
  { to: '/', label: 'publicHeader.home', end: true },
  { to: '/kerkese', label: 'publicHeader.submit' },
  { to: '/gjurmo', label: 'publicHeader.track' },
]

/** STEP 42: the link's look on the dark bar, the landing page's: the current page in sky blue with a line
    under it (and aria-current), the others light grey turning white on hover. */
// eslint-disable-next-line react-refresh/only-export-components
export function portalLinkClass(isActive) {
  return [
    'rounded-sm border-b-2 pt-1 pb-1.5 text-meta font-medium whitespace-nowrap transition-colors sm:text-body',
    'focus-visible:ring-[3px] focus-visible:ring-civic-sky/50 focus-visible:outline-none',
    isActive ? 'border-civic-sky text-civic-sky-light' : 'border-transparent text-slate-300 hover:text-white',
  ].join(' ')
}

/** The citizen portal's header (spec 5.3). STEP 42: the dark blue bar of the landing page ("Kreu"), the same on
    every public page, so the portal reads as one product; white brand text, the current page highlighted.
    With `back` / `crumbs` (STEP 34) a compact line under it holds "←" and the breadcrumb, so the page starts
    with its title. */
export default function PublicHeader({ back, crumbs }) {
  const { t } = useTranslation()
  return (
    <header data-testid="portal-header">
      <div className="border-b border-white/[0.08] bg-civic-night" data-testid="portal-bar">
        <div className="flex min-h-[68px] flex-wrap items-center gap-x-3 gap-y-2 px-4 py-2.5 sm:px-10">
          <Link to="/" className="flex min-w-0 items-center gap-3 rounded-sm focus-visible:ring-[3px] focus-visible:ring-civic-sky/50 focus-visible:outline-none">
            <Stema className="h-9" />
            <div className="flex min-w-0 flex-col">
              <span className="truncate text-body-lg font-bold text-white">{t('brand.municipality')}</span>
              <span className="hidden text-caption text-slate-300 sm:inline">{t('brand.portal')}</span>
            </div>
          </Link>
          <div className="hidden flex-1 sm:block" />
          <nav aria-label={t('publicHeader.nav')} className="flex w-full items-center justify-between gap-3 sm:w-auto sm:justify-start sm:gap-7">
            {LINKS.map((link) => (
              <NavLink key={link.to} to={link.to} end={link.end} className={({ isActive }) => portalLinkClass(isActive)} data-testid="portal-link">
                {t(link.label)}
              </NavLink>
            ))}
            <LanguageSwitcher tone="dark" />
          </nav>
        </div>
      </div>
      {(back || crumbs) && (
        <div className="flex h-12 items-center border-b border-line bg-surface px-4 sm:px-10">
          <HeaderTrail parent={back} crumbs={crumbs} />
        </div>
      )}
    </header>
  )
}
