import { useTranslation } from 'react-i18next'
import { Link, NavLink } from 'react-router-dom'
import LanguageSwitcher from './LanguageSwitcher'
import { HeaderTrail } from './PageHeader'
import { Stema } from './ui'

const LINKS = [
  { to: '/', label: 'publicHeader.home', end: true },
  { to: '/gjurmo', label: 'publicHeader.track' },
]

/** White header of the citizen portal pages (spec 5.3). With `back` / `crumbs` (STEP 34) a compact
    line under it holds "←" and the breadcrumb, so the page starts with its title. */
export default function PublicHeader({ back, crumbs }) {
  const { t } = useTranslation()
  return (
    <header className="border-b border-line bg-surface">
      <div className="flex min-h-[68px] flex-wrap items-center gap-x-3 gap-y-2 px-4 py-2.5 sm:px-10">
        <Link to="/" className="flex min-w-0 items-center gap-3 rounded-sm focus-visible:ring-[3px] focus-visible:ring-primary/30 focus-visible:outline-none">
          <Stema className="h-9" />
          <div className="flex min-w-0 flex-col">
            <span className="truncate text-body-lg font-bold text-ink">{t('brand.municipality')}</span>
            <span className="hidden text-caption text-ink-2 sm:inline">{t('brand.portal')}</span>
          </div>
        </Link>
        <div className="hidden flex-1 sm:block" />
        <nav className="flex w-full items-center justify-between gap-4 sm:w-auto sm:justify-start sm:gap-8">
          {LINKS.map((link) => (
            <NavLink
              key={link.to}
              to={link.to}
              end={link.end}
              className={({ isActive }) =>
                `rounded-sm text-body font-medium focus-visible:ring-[3px] focus-visible:ring-primary/30 focus-visible:outline-none ${isActive ? 'text-ink' : 'text-ink-2 hover:text-ink'}`
              }
            >
              {t(link.label)}
            </NavLink>
          ))}
          <LanguageSwitcher />
        </nav>
      </div>
      {(back || crumbs) && (
        <div className="flex h-12 items-center border-t border-line px-4 sm:px-10">
          <HeaderTrail parent={back} crumbs={crumbs} />
        </div>
      )}
    </header>
  )
}
