import {
  Ban,
  BadgeCheck,
  Bell,
  Briefcase,
  CalendarDays,
  ClipboardList,
  FileText,
  FolderTree,
  LayoutDashboard,
  Scale,
  ScrollText,
  Users,
} from 'lucide-react'

/* The sidebar of each role: only what that role can use, in this order.
   Groups may have a heading (an i18n key). An item may have sub-items
   (the tabs of "Caktimi i rasteve", opened with ?tab=). */

export const NAV = {
  admin: [
    { items: [{ label: 'nav.overview', to: '/admin', icon: LayoutDashboard }] },
    {
      heading: 'nav.groups.admin',
      items: [
        { label: 'nav.users', to: '/admin/perdoruesit', icon: Users },
        { label: 'nav.titles', to: '/admin/titujt', icon: BadgeCheck },
        { label: 'nav.categories', to: '/admin/kategorite', icon: FolderTree },
        { label: 'nav.audit', to: '/admin/audit', icon: ScrollText },
        { label: 'nav.legalBases', to: '/admin/baza-ligjore', icon: Scale },
      ],
    },
  ],
  drejtor: [
    {
      items: [
        { label: 'nav.panel', to: '/drejtor', icon: LayoutDashboard },
        {
          label: 'nav.assignment',
          to: '/drejtor/caktimi',
          icon: ClipboardList,
          children: [
            { label: 'assignment.tabWaiting', to: '/drejtor/caktimi?tab=waiting', tab: 'waiting' },
            { label: 'assignment.tabAssigned', to: '/drejtor/caktimi?tab=assigned', tab: 'assigned' },
            { label: 'assignment.tabRequests', to: '/drejtor/caktimi?tab=requests', tab: 'requests' },
          ],
        },
      ],
    },
    {
      heading: 'nav.groups.inspection',
      items: [
        { label: 'nav.procesverbals', to: '/procesverbalet', icon: FileText },
        { label: 'nav.legalBases', to: '/drejtor/baza-ligjore', icon: Scale },
      ],
    },
    {
      heading: 'nav.groups.team',
      items: [
        { label: 'nav.inspectors', to: '/drejtor/inspektore', icon: Users },
        { label: 'nav.leave', to: '/drejtor/pushimet', icon: CalendarDays },
      ],
    },
    {
      heading: 'nav.groups.other',
      items: [
        { label: 'nav.cancelled', to: '/drejtor/anuluara', icon: Ban },
        { label: 'nav.notifications', to: '/njoftimet', icon: Bell },
      ],
    },
  ],
  inspektor: [
    {
      items: [
        { label: 'nav.panel', to: '/inspektor', icon: LayoutDashboard },
        { label: 'nav.myCases', to: '/inspektor/rastet', icon: Briefcase },
        { label: 'nav.procesverbals', to: '/procesverbalet', icon: FileText },
        { label: 'nav.notifications', to: '/njoftimet', icon: Bell },
      ],
    },
  ],
}

/** The groups of the role's sidebar (empty for an unknown role). */
export function navFor(role) {
  return NAV[role] ?? []
}

/** Every link of the role, sub-items included (for tests and checks). */
export function navLinks(role) {
  return navFor(role).flatMap((group) => group.items.flatMap((item) => [item, ...(item.children ?? [])]))
}

/** The tab a "Caktimi" sub-item points to is active when the URL's ?tab= matches (default: waiting). */
export function isTabActive(child, pathname, search) {
  if (pathname !== '/drejtor/caktimi') return false
  const tab = new URLSearchParams(search).get('tab') || 'waiting'
  return tab === child.tab
}
