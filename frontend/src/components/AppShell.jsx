import { Menu, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/useAuth'
import LanguageSwitcher from './LanguageSwitcher'
import PageHeader from './PageHeader'
import { panelPath } from '../nav/back'
import { useUnread } from '../pages/biseda/unread'
import { isTabActive, navFor } from './nav'
import { Stema } from './ui'

function initials(user) {
  return `${user.emri[0] ?? ''}${user.mbiemri[0] ?? ''}`.toUpperCase()
}

const ITEM = 'flex items-center gap-2.5 rounded-sm px-3 py-2.5 text-body leading-none'
const ACTIVE = 'bg-primary font-semibold text-white'
const IDLE = 'font-medium text-on-dark-2 hover:bg-white/5 hover:text-on-dark'

/** The team chat's unread count (STEP 31), kept fresh while the sidebar is shown. */
function UnreadBadge() {
  const { t } = useTranslation()
  const count = useUnread(true)
  if (!count) return null
  return (
    <span className="ml-auto min-w-[20px] rounded-pill bg-danger px-1.5 py-0.5 text-center text-micro font-bold text-white" data-testid="chat-unread"
      aria-label={t('chat.unread', { count })}>
      {count > 99 ? '99+' : count}
    </span>
  )
}

function NavItem({ item }) {
  const { t } = useTranslation()
  const { pathname, search } = useLocation()
  const Icon = item.icon
  return (
    <li>
      <NavLink to={item.to} end className={({ isActive }) => `${ITEM} ${isActive ? ACTIVE : IDLE}`} data-nav={item.to}>
        <Icon size={17} strokeWidth={1.9} aria-hidden="true" />
        {t(item.label)}
        {item.badge === 'chat' && <UnreadBadge />}
      </NavLink>
      {item.children && pathname === item.to && (
        <ul className="mt-1 ml-[30px] flex flex-col gap-0.5 border-l border-white/10 pl-2.5">
          {item.children.map((child) => {
            const active = isTabActive(child, pathname, search)
            return (
              <li key={child.to}>
                <Link
                  to={child.to}
                  aria-current={active ? 'page' : undefined}
                  data-nav={child.to}
                  className={`block rounded-sm px-2.5 py-2 text-meta ${
                    active ? 'bg-white/10 font-semibold text-on-dark' : 'font-medium text-on-dark-2 hover:text-on-dark'
                  }`}
                >
                  {t(child.label)}
                </Link>
              </li>
            )
          })}
        </ul>
      )}
    </li>
  )
}

/** Navy sidebar (spec 6.9): the role's groups, an icon per item, the active page highlighted. */
function Sidebar({ user, open, onClose, onLogout }) {
  const { t } = useTranslation()
  return (
    <aside
      id="sidebar"
      data-testid="sidebar"
      data-open={open}
      className={`${open ? 'flex' : 'hidden'} fixed inset-y-0 left-0 z-40 w-[264px] flex-col gap-1.5 overflow-y-auto bg-sidebar px-5 py-6
        md:sticky md:top-0 md:flex md:h-screen md:w-[248px] md:shrink-0`}
    >
      <div className="flex items-center gap-3 pb-4">
        <Stema className="h-[38px]" />
        <div className="flex flex-1 flex-col gap-px">
          <span className="text-card-title font-bold text-on-dark">Inspektorati AI</span>
          <span className="text-caption text-on-dark-2">{t('brand.municipality')}</span>
        </div>
        <button type="button" onClick={onClose} aria-label={t('nav.closeMenu')} title={t('nav.closeMenu')} className="rounded-sm p-1 text-on-dark-2 hover:text-on-dark md:hidden">
          <X size={18} />
        </button>
      </div>

      <nav aria-label={t('nav.menu')} className="flex flex-col gap-4">
        {navFor(user.role).map((group, index) => (
          <div key={group.heading ?? index} className="flex flex-col gap-1">
            {group.heading && (
              <span className="px-3 pb-1 text-eyebrow font-semibold tracking-wide text-on-dark-2/70 uppercase">{t(group.heading)}</span>
            )}
            <ul className="flex flex-col gap-1">
              {group.items.map((item) => (
                <NavItem key={item.to} item={item} />
              ))}
            </ul>
          </div>
        ))}
      </nav>

      <div className="flex-1" />

      <div className="mt-4 flex items-center gap-2.5 rounded-btn-lg bg-sidebar-card px-3 py-2.5">
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary text-meta font-bold text-white">
          {initials(user)}
        </div>
        <div className="flex min-w-0 flex-1 flex-col gap-px">
          <span className="truncate text-meta font-semibold text-on-dark">
            {user.emri} {user.mbiemri}
          </span>
          <span className="text-eyebrow text-on-dark-2">{t(`roleTitles.${user.role}`)}</span>
        </div>
        <button
          type="button"
          onClick={onLogout}
          className="rounded-sm px-2 py-1 text-caption font-semibold text-on-dark-2 hover:bg-white/5 hover:text-on-dark"
        >
          {t('nav.logout')}
        </button>
      </div>
    </aside>
  )
}

/** Staff app shell (spec 5.1): sidebar + top bar + content area. On a phone the sidebar is
    hidden behind a ☰ button and closes after choosing a page. STEP 27: the page's own header
    (← Kthehu, the breadcrumb, the title and what the page is for) opens the content area;
    `back` = the parent page when there is no history (dashboards pass none). A page directly
    under the panel passes only `section` (its nav i18n key): back → the panel, and the
    breadcrumb "Paneli › <section>". */
export default function AppShell({ title, subtitle, back, crumbs, section, actions, children }) {
  const { t } = useTranslation()
  const { user, logout } = useAuth()
  const panel = panelPath(user.role)
  const trail = crumbs ?? (section ? [{ key: 'nav.panel', to: panel }, { key: section }] : undefined)
  const parent = back ?? (section ? panel : undefined)
  const navigate = useNavigate()
  const location = useLocation()
  const [open, setOpen] = useState(false)

  // a new page closes the phone menu
  const [shownFor, setShownFor] = useState(location.key)
  if (shownFor !== location.key) {
    setShownFor(location.key)
    if (open) setOpen(false)
  }

  useEffect(() => {
    if (!open) return
    const onKey = (event) => event.key === 'Escape' && setOpen(false)
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [open])

  async function handleLogout() {
    await logout()
    navigate('/kycu', { replace: true })
  }

  return (
    <div className="min-h-screen md:flex">
      {open && <div className="fixed inset-0 z-30 bg-ink/40 md:hidden" onClick={() => setOpen(false)} aria-hidden="true" />}
      <Sidebar user={user} open={open} onClose={() => setOpen(false)} onLogout={handleLogout} />
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-[60px] shrink-0 items-center justify-between gap-4 border-b border-line bg-white px-4 sm:px-7">
          <button
            type="button"
            onClick={() => setOpen(true)}
            aria-label={t('nav.menu')}
            title={t('nav.menu')}
            aria-controls="sidebar"
            aria-expanded={open}
            data-testid="menu"
            className="rounded-sm border border-line p-2 text-ink-2 hover:text-ink md:hidden"
          >
            <Menu size={18} />
          </button>
          <div className="hidden md:block" />
          <div className="flex items-center gap-3">
            <LanguageSwitcher />
            <div
              className="flex h-9 w-9 items-center justify-center rounded-full bg-primary-tint text-meta font-bold text-primary"
              title={`${user.emri} ${user.mbiemri}`}
            >
              {initials(user)}
            </div>
          </div>
        </header>
        <main className="flex flex-1 flex-col gap-5 px-4 py-6 sm:px-7">
          <PageHeader title={title} subtitle={subtitle} back={parent} crumbs={trail} actions={actions} />
          {children}
        </main>
      </div>
    </div>
  )
}
