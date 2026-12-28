import {
  BadgeCheck,
  BarChart3,
  Bell,
  BookOpenCheck,
  Briefcase,
  CalendarDays,
  ClipboardCheck,
  ClipboardList,
  FileText,
  FlaskConical,
  FolderTree,
  Gavel,
  Hourglass,
  LayoutDashboard,
  Map as MapIcon,
  ListChecks,
  MessagesSquare,
  NotebookPen,
  Receipt,
  Scale,
  ScrollText,
  Stamp,
  Users,
} from 'lucide-react'

/* The sidebar of each role: only what that role can use, in this order.
   Groups may have a heading (an i18n key). An item may have sub-items
   (the tabs of "Caktimi i rasteve", opened with ?tab=). `badge: 'chat'` shows the
   team chat's unread count next to it. */

// "Evidenca": the case register, the statistical report and the deadline types (director + admin)
const REGISTER_GROUP = {
  heading: 'nav.groups.register',
  items: [
    { label: 'nav.register', to: '/evidenca', icon: BookOpenCheck },
    { label: 'nav.report', to: '/raporti', icon: BarChart3 },
    { label: 'nav.deadlineTypes', to: '/llojet-parashtreses', icon: Hourglass },
  ],
}

// "Raportet e punës": the inspectors' work reports (STEP 30) — not "Raporti statistikor" above
const WORK_REPORTS = { label: 'nav.workReports', to: '/raportet', icon: NotebookPen }

// "Harta e ankesave": the offline map of the cases (STEP 32): the director sees all, an inspector their own
const MAP = { label: 'nav.map', to: '/harta', icon: MapIcon }

// "Vendimet për gjobë": the fine decisions (STEP 35), the admin's read-only list. STEP 40: the inspector has
// "Vendimet" (their team's) and the director "Vendimet e përfunduara" (issued only) in the main flow below.
const FINE_DECISIONS = { label: 'nav.fineDecisions', to: '/vendimet-gjobe', icon: Receipt }

// "Biseda e ekipit": the group chat of the director and the inspectors (STEP 31)
const TEAM_CHAT = { label: 'nav.chat', to: '/biseda', icon: MessagesSquare, badge: 'chat' }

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
    {
      // the lists behind the procesverbal dropdowns (STEP 23)
      heading: 'nav.groups.procesverbal',
      items: [
        { label: 'nav.inspectionTypes', to: '/admin/llojet-inspektimit', icon: ClipboardCheck },
        { label: 'nav.deviationReasons', to: '/admin/arsyet-devijimit', icon: ListChecks },
        { label: 'nav.sampleTypes', to: '/admin/llojet-mostrave', icon: FlaskConical },
        { label: 'nav.measures', to: '/admin/masat', icon: Gavel },
        FINE_DECISIONS,
        { label: 'nav.fineTemplate', to: '/admin/shablloni-vendimit', icon: Stamp },
      ],
    },
    REGISTER_GROUP,
    { heading: 'nav.groups.team', items: [WORK_REPORTS] },
  ],
  drejtor: [
    {
      items: [
        { label: 'nav.panel', to: '/drejtor', icon: LayoutDashboard },
        // STEP 40, the main flow: assign the requests; see the finished procesverbale and decisions
        {
          label: 'nav.assignment',
          to: '/drejtor/caktimi',
          icon: ClipboardList,
          children: [
            { label: 'assignment.tabWaiting', to: '/drejtor/caktimi?tab=waiting', tab: 'waiting' },
            { label: 'assignment.tabAssigned', to: '/drejtor/caktimi?tab=assigned', tab: 'assigned' },
            { label: 'assignment.tabRequests', to: '/drejtor/caktimi?tab=requests', tab: 'requests' },
            { label: 'assignment.tabCancelled', to: '/drejtor/caktimi?tab=cancelled', tab: 'cancelled' },
          ],
        },
        { label: 'nav.procesverbalsDone', to: '/drejtor/procesverbalet', icon: FileText },
        { label: 'nav.decisionsDone', to: '/drejtor/vendimet', icon: Receipt },
      ],
    },
    {
      heading: 'nav.groups.inspection',
      items: [MAP, { label: 'nav.legalBases', to: '/drejtor/baza-ligjore', icon: Scale }],
    },
    REGISTER_GROUP,
    {
      heading: 'nav.groups.team',
      items: [
        TEAM_CHAT,
        { label: 'nav.inspectors', to: '/drejtor/inspektore', icon: Users },
        { label: 'nav.leave', to: '/drejtor/pushimet', icon: CalendarDays },
        WORK_REPORTS,
      ],
    },
    { heading: 'nav.groups.other', items: [{ label: 'nav.notifications', to: '/njoftimet', icon: Bell }] },
  ],
  inspektor: [
    {
      items: [
        { label: 'nav.panel', to: '/inspektor', icon: LayoutDashboard },
        // STEP 40, the main flow: the request → its procesverbal → its decision
        { label: 'nav.myRequests', to: '/inspektor/kerkesat', icon: Briefcase },
        { label: 'nav.procesverbals', to: '/inspektor/procesverbalet', icon: FileText },
        { label: 'nav.decisions', to: '/inspektor/vendimet', icon: Receipt },
        MAP,
        { label: 'nav.myReports', to: '/inspektor/raportet', icon: NotebookPen },
        { label: 'nav.myLeave', to: '/inspektor/pushimet', icon: CalendarDays },
        TEAM_CHAT,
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
