import { BarChart3, BookOpenCheck, Briefcase, ClipboardList, FileText, Receipt } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useAuth } from '../auth/useAuth'
import AppShell from '../components/AppShell'
import { Alert, Button, Card, Pill } from '../components/ui'
import { longDate } from '../utils/date'
import AfatetCard from './evidenca/AfatetCard'
import PerKategorizim from './kategorizim/PerKategorizim'
import Njoftimet from './Njoftimet'
import RastetEMia from './RastetEMia'

// STEP 27: what each role does here, and shortcuts to its main pages
const SHORTCUTS = {
  inspektor: [
    { to: '/inspektor/kerkesat', label: 'nav.myRequests', icon: Briefcase },
    { to: '/inspektor/procesverbalet', label: 'nav.procesverbals', icon: FileText },
    { to: '/inspektor/vendimet', label: 'nav.decisions', icon: Receipt },
  ],
  drejtor: [
    { to: '/drejtor/caktimi', label: 'nav.assignment', icon: ClipboardList },
    { to: '/drejtor/procesverbalet', label: 'nav.procesverbalsDone', icon: FileText },
    { to: '/drejtor/vendimet', label: 'nav.decisionsDone', icon: Receipt },
    { to: '/evidenca', label: 'nav.register', icon: BookOpenCheck },
    { to: '/raporti', label: 'nav.report', icon: BarChart3 },
  ],
}

/** The staff panel of the inspector and the director: what this role does, shortcuts, and the
    role's cards (cases, deadlines, requests waiting for categorization, notifications). */
export default function Dashboard({ role }) {
  const { t } = useTranslation()
  const { user, welcome, dismissWelcome } = useAuth()
  // Keep this page's copy of the post-login greeting, and clear the shared one
  // so it does not come back when the user returns to the dashboard later.
  const [greeting, setGreeting] = useState(welcome)

  useEffect(() => {
    if (welcome) dismissWelcome()
  }, [welcome, dismissWelcome])

  return (
    <AppShell title={t('dashboard.title')} subtitle={t('dashboard.subtitle', { date: longDate() })}>
      {greeting && (
        <Alert tone="green" onClose={() => setGreeting(null)}>
          {t('login.welcome', { emri: greeting.emri, role: t(`roles.${greeting.role}`) })}
        </Alert>
      )}
      <Card data-testid="paneli-hyrje">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-card-title font-bold text-ink">{t('dashboard.hello', { emri: user.emri })}</h2>
          <Pill tone="teal">{t(`roles.${user.role}`)}</Pill>
        </div>
        <p className="text-body text-ink-2" data-testid="roli-pershkrim">{t(`dashboard.intro.${role}`)}</p>
        <div className="flex flex-wrap gap-2">
          {(SHORTCUTS[role] ?? []).map(({ to, label, icon: Icon }, index) => (
            <Button key={to} to={to} size="sm" variant={index === 0 ? 'primary' : 'secondary'} data-testid="shkurtore">
              <Icon size={15} aria-hidden="true" />
              {t(label)}
            </Button>
          ))}
        </div>
      </Card>
      {(role === 'inspektor' || role === 'drejtor') && (
        <div className="grid grid-cols-[minmax(0,1fr)] gap-5 lg:grid-cols-[minmax(0,1fr)_360px] lg:items-start">
          <div className="flex flex-col gap-5">
            {role === 'inspektor' && <RastetEMia />}
            {role === 'drejtor' && <AfatetCard />}
            <PerKategorizim />
          </div>
          <Njoftimet />
        </div>
      )}
    </AppShell>
  )
}
