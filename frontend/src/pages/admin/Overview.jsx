import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import { useAuth } from '../../auth/useAuth'
import AppShell from '../../components/AppShell'
import { Alert, Card } from '../../components/ui'
import { statusLabel, subcategoryLabel } from '../../labels'
import { longDate } from '../../utils/date'
import { CancelledTable } from '../caktimi/CaseActions'
import { fullName } from '../caktimi/helpers'
import AfatetCard from '../evidenca/AfatetCard'
import AiUsageCard from './AiUsageCard'

/* Admin overview (/admin): the key numbers (GET /admin/statistika), today's Gemini usage (STEP 31), the legal
   deadlines and the cancelled cases. */

function Tile({ label, value, testid }) {
  return (
    <Card className="flex-1 gap-1" data-testid={testid}>
      <span className="text-eyebrow font-semibold text-ink-2 uppercase">{label}</span>
      <span className="text-stat font-bold text-ink">{value}</span>
    </Card>
  )
}

function Bars({ rows }) {
  const max = Math.max(1, ...rows.map((r) => r.value))
  return (
    <ul className="flex flex-col gap-2">
      {rows.map((row) => (
        <li key={row.key} className="flex items-center gap-3">
          <span className="w-[200px] shrink-0 truncate text-meta text-ink">{row.label}</span>
          <span className="h-2 flex-1 rounded-pill bg-neutral-tint">
            <span className="block h-2 rounded-pill bg-primary" style={{ width: `${(row.value / max) * 100}%` }} />
          </span>
          <span className="w-[90px] shrink-0 text-right text-meta font-semibold text-ink">{row.text ?? row.value}</span>
        </li>
      ))}
    </ul>
  )
}

export default function Overview() {
  const { t } = useTranslation()
  const { welcome, dismissWelcome } = useAuth()
  // the post-login greeting, shown once (as on the other dashboards)
  const [greeting, setGreeting] = useState(welcome)
  const [stats, setStats] = useState(null)
  const [cancelled, setCancelled] = useState([])
  const [error, setError] = useState('')

  useEffect(() => {
    if (welcome) dismissWelcome()
  }, [welcome, dismissWelcome])

  useEffect(() => {
    Promise.all([api.get('/admin/statistika'), api.get('/kerkesa/anuluara')])
      .then(([s, c]) => {
        setStats(s.data)
        setCancelled(c.data)
      })
      .catch((err) => setError(errorMessage(err)))
  }, [])

  const none = <p className="text-meta text-ink-2">{t('adminOverview.none')}</p>

  return (
    <AppShell title={t('adminOverview.title')} subtitle={t('adminOverview.subtitle', { date: longDate() })}>
      {greeting && (
        <Alert tone="green" onClose={() => setGreeting(null)}>
          {t('login.welcome', { emri: greeting.emri, role: t(`roles.${greeting.role}`) })}
        </Alert>
      )}
      {error && <Alert>{error}</Alert>}
      {!stats && !error && <p className="text-meta text-ink-2">{t('common.loading')}</p>}
      {stats && (
        <>
          <div className="flex flex-col gap-5 sm:flex-row">
            <Tile label={t('adminOverview.total')} value={stats.gjithsej} testid="stat-gjithsej" />
            <Tile label={t('adminOverview.activeInspectors')} value={stats.inspektore_aktive} testid="stat-inspektore" />
            <Tile label={t('adminOverview.cancelled')} value={stats.te_anuluara} testid="stat-anuluara" />
          </div>
          <AiUsageCard />
          <div className="grid gap-5 lg:grid-cols-2">
            <Card>
              <h2 className="text-card-title font-bold text-ink">{t('adminOverview.byStatus')}</h2>
              {Object.keys(stats.sipas_statusit).length === 0
                ? none
                : <Bars rows={Object.entries(stats.sipas_statusit).map(([s, n]) => ({ key: s, label: statusLabel(t, s), value: n }))} />}
            </Card>
            <Card>
              <h2 className="text-card-title font-bold text-ink">{t('adminOverview.byCategory')}</h2>
              {stats.sipas_kategorise.length === 0 ? none : (
                <Bars rows={stats.sipas_kategorise.map((c, i) => ({
                  key: i,
                  label: c.nenkategoria ? subcategoryLabel(t, c.nenkategoria) : c.sektori ? subcategoryLabel(t, c.sektori) : t('adminOverview.uncategorized'),
                  value: c.numri,
                }))} />
              )}
            </Card>
          </div>
          <AfatetCard />
          <Card>
            <h2 className="text-card-title font-bold text-ink">{t('adminOverview.byInspector')}</h2>
            {stats.sipas_inspektorit.length === 0 ? none : (
              <Bars rows={stats.sipas_inspektorit.map((i) => ({
                key: i.id,
                label: fullName(i),
                value: i.gjithsej,
                text: `${i.aktive} ${t('adminOverview.active')} · ${i.gjithsej} ${t('adminOverview.allTime')}`,
              }))} />
            )}
          </Card>
          <Card className={cancelled.length ? 'overflow-hidden !pb-0' : ''}>
            <h2 className="text-card-title font-bold text-ink">{t('cancelled.title')}</h2>
            {/* the table spans the card; its first column lines up with the title */}
            <div className={cancelled.length ? '-mx-5' : ''}>
              <CancelledTable rows={cancelled} />
            </div>
          </Card>
        </>
      )}
    </AppShell>
  )
}
