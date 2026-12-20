import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import { Alert, Card, Pill } from '../../components/ui'
import { dateTime } from '../../utils/date'

/* "Përdorimi i Gemini sot" on the admin overview (STEP 31, GET /admin/ai-perdorimi): today's free-tier
   requests, what is left (and how much of it is the reserve for manual runs), the split per feature,
   the cache hits, the complaints waiting for the budget and when Google resets the quota. */

const FEATURES = ['kategorizim', 'raport', 'tjeter']

function Figure({ label, value, testid }) {
  return (
    <div className="flex flex-col gap-0.5" data-testid={testid}>
      <span className="text-eyebrow font-semibold text-ink-2 uppercase">{label}</span>
      <span className="text-card-title font-bold text-ink">{value}</span>
    </div>
  )
}

export default function AiUsageCard() {
  const { t } = useTranslation()
  const [usage, setUsage] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.get('/admin/ai-perdorimi')
      .then(({ data }) => setUsage(data))
      .catch((err) => setError(errorMessage(err)))
  }, [])

  if (error) return <Alert>{error}</Alert>
  if (!usage) return null
  const share = Math.min(100, (usage.perdorur / Math.max(1, usage.limiti_ditor)) * 100)

  return (
    <Card data-testid="ai-usage">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-card-title font-bold text-ink">{t('aiUsage.title')}</h2>
        <div className="flex-1" />
        {usage.shteruar
          ? <Pill tone="red">{t('aiUsage.exhausted')}</Pill>
          : !usage.aktiv && <Pill tone="neutral">{t('aiUsage.off')}</Pill>}
      </div>
      <p className="text-meta text-ink-2">
        {t('aiUsage.limits', { model: usage.modeli, day: usage.limiti_ditor, minute: usage.limiti_minute })}
      </p>
      <div className="flex flex-col gap-1.5">
        <div className="flex items-baseline justify-between gap-2">
          <span className="text-body font-semibold text-ink" data-testid="ai-usage-used">
            {t('aiUsage.used', { used: usage.perdorur, limit: usage.limiti_ditor })}
          </span>
          <span className="text-meta text-ink-2" data-testid="ai-usage-left">
            {t('aiUsage.left', { left: usage.mbetur, reserve: Math.min(usage.rezerva, usage.mbetur) })}
          </span>
        </div>
        <span className="h-2 rounded-pill bg-neutral-tint">
          <span className={`block h-2 rounded-pill ${usage.shteruar ? 'bg-danger' : 'bg-primary'}`} style={{ width: `${share}%` }} />
        </span>
      </div>
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
        {FEATURES.map((f) => (
          <Figure key={f} label={t(`aiUsage.features.${f}`)} value={usage.sipas_vecorise[f] ?? 0} testid={`ai-usage-${f}`} />
        ))}
        <Figure label={t('aiUsage.cacheHits')} value={usage.cache_goditje} testid="ai-usage-cache" />
        <Figure label={t('aiUsage.pending')} value={usage.ne_pritje} testid="ai-usage-pending" />
      </div>
      <p className="text-meta text-ink-2" data-testid="ai-usage-reset">
        {t('aiUsage.resets', { time: dateTime(usage.rifillon_at) })}
      </p>
    </Card>
  )
}
