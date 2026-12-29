import { Lock, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import { useToast } from '../../components/Toast'
import { Button, Card, Pill } from '../../components/ui'
import { dateTime } from '../../utils/date'
import { fullName } from '../caktimi/helpers'
import { OPEN_STATUSES, SHKALLEZIMI, URGJENCAT, escalationBadge, kompetencaDefaults, kompetencaReasons, sameChoice, savedKompetenca, stepState } from './helpers'

/* STEP 41: "Kompetenca & shkallëzimi" is part of the inspector's process. The team inspector of the assigned request
   chooses the urgency and the escalation step (1 Vërejtje · 2 Afat · 3 Riinspektim · 4 Gjobë); the system's suggestion
   is preselected with a short reason. The choice is saved, audited and prefilled into the procesverbal's measure
   (Gjobë → "Krijo vendim"). Everyone else — the director first — sees the same card read-only, labelled
   "Zgjedhur nga inspektori"; the API refuses their changes. "I dërgohet": the one directorate, shown, not chosen. */

function Label({ children }) {
  return <span className="w-[104px] shrink-0 text-meta font-medium text-ink-2">{children}</span>
}

export function KompetencaCard({ detail, onSaved }) {
  const { t } = useTranslation()
  const toast = useToast()
  const kompetenca = detail.kompetenca
  const editable = Boolean(kompetenca?.mund_ta_ndryshoje)
  // the inspector starts from the suggestion; a read-only card shows only what is saved
  const [choice, setChoice] = useState(() => (kompetenca?.mund_ta_ndryshoje ? kompetencaDefaults(kompetenca) : savedKompetenca(kompetenca)))
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  if (!kompetenca) return null
  const suggestion = kompetenca.propozimi
  const changed = !kompetenca.zgjedhur || !sameChoice(choice, kompetenca)
  const set = (field, value) => setChoice((current) => ({ ...current, [field]: value }))

  async function save() {
    setSaving(true)
    setError('')
    try {
      const { data } = await api.patch(`/kerkesa/${detail.id}/kompetenca`, choice)
      onSaved(data)
      toast(t('competence.saved'))
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  let status
  if (kompetenca.zgjedhur) {
    status = t('competence.chosenBy', { name: kompetenca.zgjedhur_nga ? fullName(kompetenca.zgjedhur_nga) : '—', date: dateTime(kompetenca.zgjedhur_at) })
  } else if (OPEN_STATUSES.includes(detail.status)) {
    status = t('competence.beforeAssignment')
  } else {
    status = editable ? t('competence.notChosenYours') : t('competence.notChosen')
  }

  return (
    <Card
      data-testid="kompetenca"
      data-readonly={editable ? 'false' : 'true'}
      data-chosen={kompetenca.zgjedhur ? 'true' : 'false'}
      aria-disabled={editable ? undefined : 'true'}
      className={editable ? 'border-primary/50' : 'bg-sunken'}
    >
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-card-title font-bold text-ink">{t('categorization.competence')}</h2>
        <div className="flex-1" />
        {!editable && (
          <span data-testid="zgjedhur-nga-inspektori">
            <Pill tone="neutral"><Lock size={11} className="mr-1 inline" aria-hidden="true" />{t('competence.chosenByInspector')}</Pill>
          </span>
        )}
      </div>
      <p className={`text-meta ${kompetenca.zgjedhur ? 'text-ink' : 'text-ink-2'}`} data-testid="kompetenca-statusi">{status}</p>

      <div className="flex items-center gap-3">
        <Label>{t('categorization.sentTo')}</Label>
        <span data-testid="kompetenca-drejtoria"><Pill tone="teal">{t('categorization.directorate')}</Pill></span>
      </div>
      <div className="flex items-center gap-3">
        <Label>{t('categorization.urgency')}</Label>
        <div role="radiogroup" aria-label={t('categorization.urgency')} aria-readonly={!editable} data-group="urgjenca" className="flex flex-wrap gap-2">
          {URGJENCAT.map((u) => (
            <button
              key={u.value}
              type="button"
              role="radio"
              aria-checked={choice.urgjenca === u.value}
              data-value={u.value}
              disabled={!editable || saving}
              onClick={() => set('urgjenca', u.value)}
              className={`rounded-pill px-3 py-1.5 text-meta font-semibold transition-colors disabled:cursor-default ${
                choice.urgjenca === u.value ? 'bg-primary text-white' : 'bg-neutral-tint text-ink-2 enabled:hover:bg-line'
              } ${editable ? '' : 'opacity-70'}`}
            >
              {t(`urgency.${u.value}`)}
            </button>
          ))}
        </div>
      </div>
      <div className="h-px bg-line" />
      <span className="text-eyebrow font-semibold text-ink-2 uppercase">{t('categorization.escalationAssigned')}</span>
      <div role="radiogroup" aria-label={t('categorization.escalation')} aria-readonly={!editable} data-group="shkallezimi" className="grid grid-cols-2 gap-1.5 sm:grid-cols-4">
        {SHKALLEZIMI.map((nivel) => {
          const state = stepState(nivel, choice.shkallezim_nivel)
          return (
            <button
              key={nivel}
              type="button"
              role="radio"
              aria-checked={state === 'current'}
              aria-label={t(`escalation.${nivel}`)}
              data-nivel={nivel}
              disabled={!editable || saving}
              onClick={() => set('shkallezim_nivel', nivel)}
              className={`flex items-center justify-center gap-1.5 rounded-sm px-2 py-[9px] text-caption disabled:cursor-default ${
                { done: 'bg-success-bg font-medium text-success', current: 'bg-primary font-semibold text-white', upcoming: 'bg-neutral-tint font-medium text-ink-2' }[state]
              } ${editable ? '' : 'opacity-70'}`}
            >
              <span
                className={`flex h-4 w-4 items-center justify-center rounded-full text-micro font-bold ${
                  { done: 'bg-success text-white', current: 'bg-surface text-primary', upcoming: 'bg-ink-2 text-white' }[state]
                }`}
              >
                {nivel}
              </span>
              {t(`escalation.${nivel}`)}
            </button>
          )
        })}
      </div>

      {editable && (
        <>
          <div className="flex flex-col gap-1 rounded-item bg-primary-tint/50 px-3 py-2.5" data-testid="kompetenca-arsyet">
            <span className="flex items-center gap-1.5 text-eyebrow font-semibold text-primary uppercase">
              <Sparkles size={12} aria-hidden="true" />
              {t('competence.suggested')}
            </span>
            {kompetencaReasons(suggestion).map(({ key, params }) => (
              <span key={key} className="text-caption text-ink">
                {t(key, {
                  ...params,
                  value: params.value ? t(`urgency.${params.value}`) : undefined,
                  step: params.step ? `${params.step} · ${t(`escalation.${params.step}`)}` : undefined,
                  before: params.before ? `${params.before} · ${t(`escalation.${params.before}`)}` : undefined,
                })}
              </span>
            ))}
          </div>
          <p className="text-caption text-ink-2">{t('competence.measureHint')}</p>
          {error && <p className="text-caption text-danger" role="alert">{error}</p>}
          <div className="flex flex-wrap gap-2">
            <Button onClick={save} disabled={saving || !changed} data-testid="ruaj-kompetencen">
              {saving ? t('common.saving') : kompetenca.zgjedhur ? t('competence.save') : t('competence.confirm')}
            </Button>
            <Button
              variant="secondary"
              disabled={saving || sameChoice(choice, suggestion)}
              onClick={() => setChoice({ urgjenca: suggestion.urgjenca, shkallezim_nivel: suggestion.shkallezim_nivel })}
              data-testid="kompetenca-propozimi"
            >
              {t('competence.useSuggestion')}
            </Button>
          </div>
        </>
      )}
    </Card>
  )
}

/** The step of an assigned request in the lists ("Kërkesat e mia", "Caktimi"): chosen, or not yet. */
export function EscalationBadge({ item }) {
  const { t } = useTranslation()
  const badge = escalationBadge(item)
  if (!badge) return null
  return (
    <span data-testid="shkallezimi-rresht" data-nivel={badge.nivel ?? ''} data-chosen={badge.chosen ? 'true' : 'false'} className="self-start">
      <Pill tone={badge.chosen ? 'teal' : 'neutral'}>
        {badge.nivel ? t('competence.badge', { step: `${badge.nivel} · ${t(`escalation.${badge.nivel}`)}` }) : t('competence.badgeNone')}
      </Pill>
    </span>
  )
}

/** The articles the inspector chose for the request, read-only (the director; anyone not on the team):
    number, law and short text — or "Inspektori ende s'ka zgjedhur nene". */
export function ChosenArticles({ articles }) {
  const { t } = useTranslation()
  if (!articles?.length) {
    return <p className="text-meta text-ink-2" data-testid="pa-nene">{t('articles.noneChosen')}</p>
  }
  return (
    <ul className="flex flex-col gap-2" data-testid="nenet-zgjedhura">
      {articles.map((article) => (
        <li key={article.nr_katalogut} className="flex flex-col gap-0.5 rounded-item bg-sunken px-3 py-2" data-nr={article.nr_katalogut}>
          <span className="text-body font-semibold text-ink">{article.neni}</span>
          <span className="text-caption font-medium text-ink-2">{t('articles.law')}</span>
          {article.shkelja && <span className="text-meta text-ink">{article.shkelja}</span>}
        </li>
      ))}
    </ul>
  )
}
