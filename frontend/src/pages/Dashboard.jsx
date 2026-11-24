import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../api/client'
import { useAuth } from '../auth/useAuth'
import AppShell from '../components/AppShell'
import { Alert, Button, Card, Pill } from '../components/ui'
import { longDate } from '../utils/date'
import AfatetCard from './evidenca/AfatetCard'
import PerKategorizim from './kategorizim/PerKategorizim'
import Njoftimet from './Njoftimet'
import RastetEMia from './RastetEMia'

/**
 * Placeholder dashboard for each role. It calls the role's protected API route
 * (/inspektor/paneli, /drejtor/paneli, /admin/paneli) to prove access works.
 */
export default function Dashboard({ role }) {
  const { t } = useTranslation()
  const { user, welcome, dismissWelcome } = useAuth()
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  // Keep this page's copy of the post-login greeting, and clear the shared one
  // so it does not come back when the user returns to the dashboard later.
  const [greeting, setGreeting] = useState(welcome)

  useEffect(() => {
    if (welcome) dismissWelcome()
  }, [welcome, dismissWelcome])

  useEffect(() => {
    api
      .get(`/${role}/paneli`)
      .then((response) => setResult(response.data))
      .catch((err) => setError(errorMessage(err)))
  }, [role])

  const roleLabel = t(`roles.${user.role}`)

  return (
    <AppShell title={t('dashboard.title')} subtitle={t('dashboard.subtitle', { date: longDate() })}>
      {greeting && (
        <Alert tone="green" onClose={() => setGreeting(null)}>
          {t('login.welcome', { emri: greeting.emri, role: t(`roles.${greeting.role}`) })}
        </Alert>
      )}
      <div className="flex flex-col gap-5 lg:flex-row">
        <Card className="flex-1">
          <div className="flex items-center gap-2">
            <h2 className="text-card-title font-bold text-ink">{t('dashboard.hello', { emri: user.emri })}</h2>
            <div className="flex-1" />
            <Pill tone="teal">{roleLabel.toUpperCase()}</Pill>
          </div>
          <p className="text-body text-ink">{t('dashboard.placeholder', { role: roleLabel.toLowerCase() })}</p>
          {role === 'admin' && (
            <div>
              <Button to="/admin/perdoruesit" size="sm">
                {t('dashboard.manageUsers')}
              </Button>
            </div>
          )}
        </Card>

        <Card className="lg:w-[360px]">
          <div className="flex items-center">
            <h2 className="text-card-title font-bold text-ink">{t('dashboard.apiAccess')}</h2>
            <div className="flex-1" />
            {result && <Pill tone="green">{t('dashboard.allowed')}</Pill>}
            {error && <Pill tone="red">{t('dashboard.denied')}</Pill>}
          </div>
          {!result && !error && <p className="text-meta text-ink-2">{t('dashboard.checking')}</p>}
          {error && <Alert>{error}</Alert>}
          {result && (
            <dl className="flex flex-col gap-2.5">
              {[
                [t('dashboard.route'), `GET /${role}/paneli`],
                // the server's demo texts are Albanian: show their translation instead
                [t('dashboard.panel'), t(`dashboard.panels.${result.role}`)],
                [t('dashboard.message'), t('dashboard.hello', { emri: `${user.emri} ${user.mbiemri}` })],
                [t('dashboard.role'), t(`roles.${result.role}`)],
              ].map(([label, value]) => (
                <div key={label} className="flex justify-between gap-3">
                  <dt className="text-meta text-ink-2">{label}</dt>
                  <dd className="text-right text-meta font-semibold text-ink">{value}</dd>
                </div>
              ))}
            </dl>
          )}
        </Card>
      </div>
      {(role === 'inspektor' || role === 'drejtor') && (
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_360px] lg:items-start">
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
