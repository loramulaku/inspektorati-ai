import { Check, FileText, Scale } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Button, Card } from '../../components/ui'
import { ProcesverbalAction } from '../RastetEMia'
import NenetDialog from '../puna/NenetDialog'
import GjeneroVendim from '../vendim/GjeneroVendim'
import { inspectorSteps } from './helpers'

/* STEP 27: the inspector's guided flow on a request — 1. Gjej dhe konfirmo nenin → 2. Procesverbal →
   3. Konfirmo përfundimin, the next step highlighted with its action. Only navigation: each
   step opens the existing screen (the legal search, "Krijo / Hap procesverbalin"). The
   director sees the same steps without the actions. */

const TONE = {
  done: 'border-success/40 bg-success-bg/60',
  current: 'border-primary bg-primary-tint/60 ring-2 ring-primary/20',
  upcoming: 'border-line bg-sunken',
}

const DOT = {
  done: 'bg-success text-white',
  current: 'bg-primary text-white',
  upcoming: 'bg-neutral-tint text-ink-2',
}

export default function HapatInspektorit({ detail, canAct, onError, onChanged }) {
  const { t } = useTranslation()
  const steps = inspectorSteps(detail)
  const [findingArticles, setFindingArticles] = useState(false) // STEP 40: the same "Gjej nenin" as the list

  function action(step) {
    if (!canAct) return null
    if (step === 'nenet') {
      return (
        <Button size="sm" variant="soft" onClick={() => setFindingArticles(true)} data-testid="hapi-veprimi">
          <Scale size={14} aria-hidden="true" />
          {t('work.articles.find')}
        </Button>
      )
    }
    if (step === 'procesverbal') {
      return (
        <span data-testid="hapi-veprimi">
          <ProcesverbalAction item={{ ...detail, nenet_numri: detail.nenet_konfirmuara?.length ?? detail.nenet_numri }} onError={onError} onFindArticles={() => setFindingArticles(true)} />
        </span>
      )
    }
    if (detail.procesverbal_id) {
      return (
        <Button size="sm" variant="soft" to={`/procesverbal/${detail.procesverbal_id}`} data-testid="hapi-veprimi">
          <FileText size={14} aria-hidden="true" />
          {t('steps.perfundimi.action')}
        </Button>
      )
    }
    return null
  }

  return (
    <Card data-testid="hapat">
      <div className="flex flex-col gap-0.5">
        <h2 className="text-card-title font-bold text-ink">{t('steps.title')}</h2>
        <p className="text-meta text-ink-2">{t('steps.hint')}</p>
      </div>
      <ol className="grid gap-2 sm:grid-cols-3">
        {steps.map(({ step, state }, index) => (
          <li
            key={step}
            data-step={step}
            data-state={state}
            aria-current={state === 'current' ? 'step' : undefined}
            className={`flex flex-col gap-2 rounded-item border px-3 py-2.5 ${TONE[state]}`}
          >
            <div className="flex items-center gap-2">
              <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-caption font-bold ${DOT[state]}`}>
                {state === 'done' ? <Check size={13} strokeWidth={3} aria-hidden="true" /> : index + 1}
              </span>
              <span className="text-body font-semibold text-ink">{t(`steps.${step}.title`)}</span>
            </div>
            <span className="text-caption text-ink-2">{t(`steps.state.${state}`)}</span>
            {state === 'current' && action(step)}
          </li>
        ))}
      </ol>
      {/* STEP 35: the fine decision of the case's procesverbal */}
      {detail.procesverbal_id && detail.vendim_gjobe && (detail.vendim_gjobe.vendim_id || canAct) && (
        <div className="flex flex-wrap items-center gap-2 border-t border-line pt-3" data-testid="hapi-vendimi">
          <span className="text-meta font-semibold text-ink">{t('fineDecision.title')}</span>
          <div className="flex-1" />
          <GjeneroVendim procesverbalId={detail.procesverbal_id} state={detail.vendim_gjobe} canCreate={canAct} articles={detail.nenet_konfirmuara ?? []} />
        </div>
      )}
      {findingArticles && <NenetDialog kerkesaId={detail.id} onClose={() => setFindingArticles(false)} onSaved={() => onChanged?.()} />}
    </Card>
  )
}
