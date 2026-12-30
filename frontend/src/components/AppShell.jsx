import { Menu, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/useAuth'
import LanguageSwitcher from './LanguageSwitcher'
import ThemeToggle from './ThemeToggle'
import PageHeader, { HeaderTrail } from './PageHeader'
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
              <span className="px-3 pb-1 text-eyebrow font-semibold tracking-wide text-on-dark-2 uppercase">{t(group.heading)}</span>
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

/** The visible height, as --app-h on <html>, for the full-height pages: on a phone the on-screen
    keyboard shrinks it (visualViewport), so the chat's input stays above the keyboard. */
function useAppHeight(active) {
  useEffect(() => {
    const viewport = window.visualViewport
    if (!active || !viewport) return undefined
    const root = document.documentElement
    const update = () => root.style.setProperty('--app-h', `${Math.round(viewport.height)}px`)
    update()
    viewport.addEventListener('resize', update)
    return () => {
      viewport.removeEventListener('resize', update)
      root.style.removeProperty('--app-h')
    }
  }, [active])
}

/** Staff app shell (spec 5.1): sidebar + top bar + content area. On a phone the sidebar is
    hidden behind a ☰ button and closes after choosing a page.
    The top bar (STEP 34), one line: ☰ (phone), "←" and the breadcrumb on the left, the language and
    the user on the right. `back` = the parent page when there is no history (dashboards pass none).
    A page directly under the panel passes only `section` (its nav i18n key): back → the panel,
    and the breadcrumb "Paneli › <section>". The page body starts with its title.
    `fill` (the map, the chat, the calendar): the shell is exactly the visible height and the page
    gets the rest under its title as one frame (flex-1 min-h-0); only parts inside it scroll. */
export default function AppShell({ title, subtitle, back, crumbs, section, actions, fill = false, children }) {
  const { t } = useTranslation()
  const { user, logout } = useAuth()
  const panel = panelPath(user.role)
  const trail = crumbs ?? (section ? [{ key: 'nav.panel', to: panel }, { key: section }] : undefined)
  const parent = back ?? (section ? panel : undefined)
  const navigate = useNavigate()
  const location = useLocation()
  const [open, setOpen] = useState(false)
  useAppHeight(fill)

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
    <div className={fill ? 'h-[var(--app-h,100dvh)] overflow-hidden md:flex print:h-auto print:overflow-visible' : 'min-h-screen md:flex'} data-fill={fill || undefined}>
      {open && <div className="fixed inset-0 z-30 bg-ink/40 md:hidden" onClick={() => setOpen(false)} aria-hidden="true" />}
      <Sidebar user={user} open={open} onClose={() => setOpen(false)} onLogout={handleLogout} />
      <div className={`flex min-w-0 flex-1 flex-col ${fill ? 'h-full min-h-0 print:h-auto' : ''}`}>
        {/* the header stays at the top while the page scrolls (STEP 37: sticky elements, docs/37) */}
        <header className="sticky top-0 z-20 flex h-14 shrink-0 items-center gap-2.5 border-b border-line bg-surface px-4 sm:px-6 print:static" data-testid="topbar">
          <button
            type="button"
            onClick={() => setOpen(true)}
            aria-label={t('nav.menu')}
            title={t('nav.menu')}
            aria-controls="sidebar"
            aria-expanded={open}
            data-testid="menu"
            className="shrink-0 rounded-sm border border-line p-2 text-ink-2 hover:text-ink md:hidden"
          >
            <Menu size={18} />
          </button>
          <HeaderTrail parent={parent} crumbs={trail} />
          <div className="ml-auto flex shrink-0 items-center gap-2.5">
            <ThemeToggle />
            <LanguageSwitcher />
            <div
              className="flex h-9 w-9 items-center justify-center rounded-full bg-primary-tint text-meta font-bold text-primary"
              title={`${user.emri} ${user.mbiemri}`}
            >
              {initials(user)}
            </div>
          </div>
        </header>
        <main
          className={`flex flex-col gap-4 px-4 py-5 sm:px-6 ${fill ? `min-h-0 flex-1 ${fill === 'table' ? 'overflow-y-auto' : 'overflow-hidden'} print:overflow-visible` : 'flex-1'}`}
        >
          <PageHeader title={title} subtitle={subtitle} actions={actions} />
          {children}
        </main>
      </div>
    </div>
  )
}
