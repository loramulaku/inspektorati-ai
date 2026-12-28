import {
  Bus,
  Car,
  Check,
  Construction,
  Droplets,
  Ellipsis,
  Flower2,
  Heater,
  Info,
  Lightbulb,
  LoaderCircle,
  Megaphone,
  PawPrint,
  Scale,
  Sparkles,
  Store,
  Trash2,
  Trees,
} from 'lucide-react'
import { lazy, useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router-dom'
import { api, errorMessage } from '../../api/client'
import { useAuth } from '../../auth/useAuth'
import AppShell from '../../components/AppShell'
import LazyPart from '../../components/LazyPart'
import { useToast } from '../../components/Toast'
import { Alert, Button, Card, Loading, Pill } from '../../components/ui'
import { statusLabel, subcategoryDescription, subcategoryLabel } from '../../labels'
import { caseCrumbs, caseListPath } from '../../nav/back'
import { dateTime } from '../../utils/date'
import CaseActions from '../caktimi/CaseActions'
import { fullName } from '../caktimi/helpers'
import { confirmedBy } from '../ligji/helpers'
import HapatInspektorit from './HapatInspektorit'
import LlojiAfati from './LlojiAfati'

// the case's mini-map (STEP 32): MapLibre is loaded only with it
const MiniMap = lazy(() => import('../harta/MiniMap'))
import {
  OPEN_STATUSES,
  SHKALLEZIMI,
  STATUS_TONE,
  URGJENCA,
  URGJENCAT,
  aiChoice,
  formatConfidence,
  initialChoice,
  isCorrection,
  orderSubcategories,
  showsInspectorSteps,
  stepState,
} from './helpers'

/* "Kategorizimi & verifikimi" (Figma 28:2): the AI proposes, the inspector decides. */

const ICONS = {
  'Ujë & Kanalizim': Droplets,
  'Mbeturina & Pastërti': Trash2,
  'Rrugë & Trotuar / Gërmime': Construction,
  'Gjelbërim & Parqe': Trees,
  'Kafshë & Qarkullim': PawPrint,
  Parkim: Car,
  'Transport publik': Bus,
  'Reklama & Dekor': Megaphone,
  Varreza: Flower2,
  'Ngrohje qendrore': Heater,
  'Ndriçim publik': Lightbulb,
  Tregje: Store,
  'Të tjera': Ellipsis,
}

function AiTag() {
  return <span className="rounded-tag bg-primary-tint px-[7px] py-[3px] text-eyebrow leading-none font-bold text-primary">AI</span>
}

function Row({ label, children }) {
  return (
    <div className="flex gap-3">
      <span className="w-[104px] shrink-0 text-meta font-medium text-ink-2">{label}</span>
      <span className="min-w-0 text-body font-semibold text-ink">{children || <span className="font-normal text-ink-2">—</span>}</span>
    </div>
  )
}

function AiCard({ detail, analyzing, onAnalyze, canAnalyze }) {
  const { t } = useTranslation()
  const ai = detail.ai
  return (
    <Card>
      <div className="flex items-center gap-2">
        <AiTag />
        <h2 className="text-card-title font-bold text-ink">{t('categorization.extracted')}</h2>
      </div>

      {analyzing && (
        <div className="flex items-center gap-2.5 rounded-btn-lg bg-primary-tint px-4 py-3.5 text-body font-medium text-primary" role="status">
          <LoaderCircle size={18} className="animate-spin" />
          {t('categorization.analyzing')}
        </div>
      )}

      {!analyzing && !ai && (
        <div className="flex flex-col items-start gap-3">
          <p className="text-body text-ink-2">{t('categorization.notAnalyzed')}</p>
          {canAnalyze && (
            <Button size="sm" variant="soft" onClick={onAnalyze}>
              <Sparkles size={14} /> {t('categorization.analyze')}
            </Button>
          )}
        </div>
      )}

      {!analyzing && ai?.deshtoi && (
        <div className="flex flex-col items-start gap-3">
          {ai.ne_pritje
            ? <Alert tone="teal"><strong>{t('categorization.aiPending')}</strong> {t('categorization.aiPendingHint')}</Alert>
            : <Alert tone="amber">{t('categorization.aiFailed')}</Alert>}
          {canAnalyze && (
            <Button size="sm" variant="soft" onClick={onAnalyze}>
              <Sparkles size={14} /> {t('categorization.analyzeAgain')}
            </Button>
          )}
        </div>
      )}

      {!analyzing && ai && !ai.deshtoi && (
        <>
          <div className="flex flex-col gap-3.5">
            <Row label={t('categorization.location')}>{ai.lokacioni_nxjerre}</Row>
            <Row label={t('categorization.subject')}>{ai.subjekti_nxjerre}</Row>
            <Row label={t('categorization.duration')}>{ai.kohezgjatja}</Row>
            <Row label={t('categorization.urgency')}>
              {ai.urgjenca_propozuar && (
                <Pill tone={URGJENCA[ai.urgjenca_propozuar].tone}>{t(`urgency.${ai.urgjenca_propozuar}`)}</Pill>
              )}
            </Row>
          </div>
          <div className="h-px bg-line" />
          <div className="flex flex-col gap-2.5" data-testid="info-mungon">
            <span className="text-eyebrow font-semibold text-warning uppercase">{t('categorization.missingInfo')}</span>
            {ai.info_mungon.length > 0 ? (
              <div className="flex flex-wrap gap-2">
                {ai.info_mungon.map((item) => (
                  <Pill key={item} tone="amber">
                    {item}
                  </Pill>
                ))}
              </div>
            ) : (
              <p className="text-meta text-ink-2">{t('categorization.nothingMissing')}</p>
            )}
          </div>
        </>
      )}

      {ai && (
        <>
          <div className="h-px bg-line" />
          <p className="flex items-start gap-2 text-caption leading-4 font-medium text-ink-2">
            <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-primary-tint text-primary">
              <Info size={10} strokeWidth={3} />
            </span>
            {t('categorization.aiDisclaimer', { model: ai.model_perdorur })}
          </p>
        </>
      )}
    </Card>
  )
}

function SubcategoryRow({ sub, selected, proposed, disabled, onSelect }) {
  const { t } = useTranslation()
  const Icon = ICONS[sub.emri] ?? Ellipsis
  return (
    <button
      type="button"
      role="radio"
      aria-checked={selected}
      aria-label={subcategoryLabel(t, sub.emri)}
      data-name={sub.emri}
      disabled={disabled}
      onClick={() => onSelect(sub.id)}
      className={[
        'flex w-full items-center gap-3 rounded-item px-3.5 py-2.5 text-left transition-colors disabled:cursor-default',
        selected ? 'border-[1.5px] border-primary bg-primary-tint/50' : 'border border-transparent bg-sunken enabled:hover:border-line-strong',
      ].join(' ')}
    >
      <span
        className={`flex h-[30px] w-[30px] shrink-0 items-center justify-center rounded-sm ${
          selected ? 'bg-primary text-white' : 'bg-neutral-tint text-ink-2'
        }`}
      >
        <Icon size={16} strokeWidth={1.75} />
      </span>
      <span className="flex min-w-0 flex-1 flex-col">
        <span className="flex items-center gap-2 text-body font-semibold text-ink">
          {subcategoryLabel(t, sub.emri)}
          {proposed && <AiTag />}
        </span>
        <span className="truncate text-caption text-ink-2">{subcategoryDescription(t, sub.emri, sub.pershkrimi)}</span>
      </span>
      <span
        className={`flex h-[22px] w-[22px] shrink-0 items-center justify-center rounded-full ${
          selected ? 'bg-primary text-white' : 'border-[1.5px] border-line-strong'
        }`}
      >
        {selected && <Check size={13} strokeWidth={3} />}
      </span>
    </button>
  )
}

/** STEP 28: the way to the legal search (where the articles are confirmed) and, next to it, the
    articles already confirmed for this case. */
function ArticlesCard({ detail }) {
  const { t } = useTranslation()
  return (
    <Card className="sm:flex-row sm:items-center" data-testid="veprimet-kerkeses">
      <Button to={`/baza-ligjore?kerkesa=${detail.id}`} className="shrink-0" data-testid="gjej-nenin">
        <Scale size={18} aria-hidden="true" />
        {t('categorization.findArticle')}
      </Button>
      <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2" data-testid="nenet-konfirmuara">
        {detail.nenet_konfirmuara.length === 0 ? (
          <span className="text-meta text-ink-2">{t('articles.noneConfirmed')}</span>
        ) : (
          <>
            <span className="text-meta font-semibold text-ink">{t('articles.confirmedList')}:</span>
            {detail.nenet_konfirmuara.map((article) => (
              <span key={article.nr_katalogut} title={confirmedBy(t, article)} data-nr={article.nr_katalogut}>
                <Pill tone="green">✓ {article.neni}</Pill>
              </span>
            ))}
          </>
        )}
      </div>
    </Card>
  )
}

/** Who has the case; the director's / inspector's actions; the cancellation, if any. */
function CasePanel({ detail, available, onChanged }) {
  const { t } = useTranslation()
  const { user } = useAuth()
  return (
    <Card data-testid="rasti">
      <h2 className="text-card-title font-bold text-ink">{t('cancellation.case')}</h2>
      <Row label={t('cancellation.inspector')}>{detail.inspektori ? fullName(detail.inspektori) : t('cancellation.noInspector')}</Row>
      {detail.anulimi && (
        <div data-testid="anuluar-banner">
          <Alert tone="amber">
            {t('cancellation.banner', {
              date: dateTime(detail.anulimi.at),
              name: fullName(detail.anulimi.nga),
              reason: detail.anulimi.arsyeja,
            })}
          </Alert>
        </div>
      )}
      <CaseActions rast={detail} role={user.role} userId={user.id} available={available} onChanged={onChanged} />
    </Card>
  )
}

export default function Kategorizimi() {
  const { t } = useTranslation()
  const { user } = useAuth()
  const { id } = useParams()
  const [detail, setDetail] = useState(null)
  const [subcategories, setSubcategories] = useState([])
  const [choice, setChoice] = useState(null)
  const [loadError, setLoadError] = useState('')
  const [error, setError] = useState('')
  const toast = useToast()
  const [analyzing, setAnalyzing] = useState(false)
  const [saving, setSaving] = useState(false)
  const [available, setAvailable] = useState([])
  const [analyses, setAnalyses] = useState(0) // a new analysis brings a new type suggestion

  const show = useCallback((data) => {
    setDetail(data)
    setChoice(initialChoice(data))
  }, [])

  useEffect(() => {
    // a superseded load (React's double effect in development) must not reset a choice already made
    let current = true
    Promise.all([api.get(`/kerkesa/${id}`), api.get('/kategorite')])
      .then(([kerkesa, kategorite]) => {
        if (!current) return
        show(kerkesa.data)
        setSubcategories(kategorite.data.nenkategorite)
      })
      .catch((err) => current && setLoadError(errorMessage(err)))
    return () => {
      current = false
    }
  }, [id, show])

  // the director may reassign: who is available now
  useEffect(() => {
    if (user.role !== 'drejtor') return
    api
      .get('/kerkesa/per-caktim')
      .then((response) => setAvailable(response.data.te_lire))
      .catch(() => setAvailable([]))
  }, [user.role])

  async function caseChanged(message) {
    setError('')
    toast(message)
    try {
      show((await api.get(`/kerkesa/${id}`)).data)
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  async function analyze() {
    setError('')
    setAnalyzing(true)
    try {
      const { data } = await api.post(`/kerkesa/${id}/analyze`)
      show(data)
      setAnalyses((n) => n + 1)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setAnalyzing(false)
    }
  }

  async function confirm() {
    setError('')
    if (!choice.kategori_id) {
      setError(t('categorization.chooseFirst'))
      return
    }
    setSaving(true)
    try {
      const { data } = await api.patch(`/kerkesa/${id}/kategorizim`, choice)
      show(data)
      toast(t('categorization.saved'))
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  const back = caseListPath(user.role)
  if (loadError) {
    return (
      <AppShell title={t('categorization.title')} back={back} crumbs={caseCrumbs(user.role)}>
        <Alert>{loadError}</Alert>
      </AppShell>
    )
  }
  if (!detail || !choice) {
    return (
      <AppShell title={t('categorization.title')} back={back} crumbs={caseCrumbs(user.role)}>
        <Loading />
      </AppShell>
    )
  }

  const open = OPEN_STATUSES.includes(detail.status)
  const ai = detail.ai && !detail.ai.deshtoi ? detail.ai : null
  const ordered = orderSubcategories(subcategories, ai?.kategori_id_propozuar)
  const set = (field) => (value) => setChoice((current) => ({ ...current, [field]: value }))
  const correcting = isCorrection(detail, choice)
  const onTeam = user.role === 'inspektor' && (detail.inspektori?.id === user.id || (detail.ekipi ?? []).some((m) => m.id === user.id))

  return (
    <AppShell
      title={t('categorization.title')}
      subtitle={t('categorization.subtitle', { numri: detail.numri_gjurmimit })}
      back={back}
      crumbs={caseCrumbs(user.role, { id: detail.id, numri: detail.numri_gjurmimit })}
    >
      {error && <Alert>{error}</Alert>}
      {showsInspectorSteps(detail) && (
        <HapatInspektorit detail={detail} canAct={onTeam} onError={setError} onChanged={() => caseChanged(t('work.articles.saved'))} />
      )}
      <ArticlesCard detail={detail} />

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-[430px_minmax(0,1fr)] lg:items-start">
        <div className="flex flex-col gap-5">
          <Card>
            <div className="flex items-center gap-2">
              <span className="text-eyebrow font-semibold text-ink-2 uppercase">{t('categorization.originalText')}</span>
              <div className="flex-1" />
              <Pill tone={STATUS_TONE[detail.status] ?? 'neutral'}>{statusLabel(t, detail.status)}</Pill>
            </div>
            <blockquote className="rounded-btn-lg bg-quote px-4 py-3.5 text-body-lg whitespace-pre-line text-ink" data-testid="teksti-origjinal">
              “{detail.teksti_origjinal}”
            </blockquote>
            <div className="flex flex-col gap-2">
              <Row label={t('categorization.type')}>{t(`types.${detail.lloji}`)}</Row>
              <Row label={t('categorization.submitted')}>{dateTime(detail.created_at)}</Row>
              <Row label={t('categorization.location')}>{detail.lokacioni}</Row>
              <Row label={t('categorization.applicant')}>{detail.aplikuesi}</Row>
              <Row label={t('categorization.contact')}>{[detail.aplikuesi_telefoni, detail.aplikuesi_email].filter(Boolean).join(' · ')}</Row>
              <Row label={t('categorization.attachments')}>
                {detail.bashkangjitjet.length ? t('categorization.filesCount', { count: detail.bashkangjitjet.length }) : ''}
              </Row>
            </div>
          </Card>

          <LazyPart fallback={<Card><Loading /></Card>}>
            <MiniMap detail={detail} onLocated={(vendndodhja) => setDetail((current) => ({ ...current, vendndodhja }))} />
          </LazyPart>
          <AiCard detail={detail} analyzing={analyzing} onAnalyze={analyze} canAnalyze={open} />
          <LlojiAfati kerkesaId={detail.id} refresh={analyses} />
        </div>

        <div className="flex flex-col gap-5">
          {(detail.inspektori || detail.anulimi) && (
            <CasePanel detail={detail} available={available} onChanged={caseChanged} />
          )}
          <Card>
            <div className="flex items-center gap-3">
              <h2 className="text-card-title font-bold text-ink">{t('categorization.proposedCategory')}</h2>
              <div className="flex-1" />
              {ai && (
                <span
                  className={`text-caption font-semibold ${ai.besueshmeri_e_ulet ? 'text-warning' : 'text-primary'}`}
                  data-testid="besueshmeria"
                >
                  {t('categorization.confidence', { value: formatConfidence(ai.besueshmeria) })}
                </span>
              )}
            </div>
            {ai?.besueshmeri_e_ulet && open && (
              <div data-testid="besueshmeri-e-ulet">
                <Alert tone="amber">{t('categorization.lowConfidence')}</Alert>
              </div>
            )}
            <div role="radiogroup" aria-label={t('categorization.subcategory')} data-group="nenkategoria" className="flex flex-col gap-2">
              {ordered.map((sub) => (
                <SubcategoryRow
                  key={sub.id}
                  sub={sub}
                  selected={choice.kategori_id === sub.id}
                  proposed={ai?.kategori_id_propozuar === sub.id}
                  disabled={!open}
                  onSelect={set('kategori_id')}
                />
              ))}
            </div>
          </Card>

          <Card>
            <h2 className="text-card-title font-bold text-ink">{t('categorization.competence')}</h2>
            <div className="flex items-center gap-3">
              <span className="w-[104px] shrink-0 text-meta font-medium text-ink-2">{t('categorization.sentTo')}</span>
              <Pill tone="teal">{t('categorization.directorate')}</Pill>
            </div>
            <div className="flex items-center gap-3">
              <span className="w-[104px] shrink-0 text-meta font-medium text-ink-2">{t('categorization.urgency')}</span>
              <div role="radiogroup" aria-label={t('categorization.urgency')} data-group="urgjenca" className="flex gap-2">
                {URGJENCAT.map((u) => (
                  <button
                    key={u.value}
                    type="button"
                    role="radio"
                    aria-checked={choice.urgjenca === u.value}
                    disabled={!open}
                    onClick={() => set('urgjenca')(u.value)}
                    className={`rounded-pill px-3 py-1.5 text-meta font-semibold transition-colors disabled:cursor-default ${
                      choice.urgjenca === u.value ? 'bg-primary text-white' : 'bg-neutral-tint text-ink-2 enabled:hover:bg-line'
                    }`}
                  >
                    {t(`urgency.${u.value}`)}
                  </button>
                ))}
              </div>
            </div>
            <div className="h-px bg-line" />
            <span className="text-eyebrow font-semibold text-ink-2 uppercase">{t('categorization.escalationAssigned')}</span>
            <div role="radiogroup" aria-label={t('categorization.escalation')} data-group="shkallezimi" className="grid grid-cols-2 gap-1.5 sm:grid-cols-4">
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
                    disabled={!open}
                    onClick={() => set('shkallezim_nivel')(nivel)}
                    className={`flex items-center justify-center gap-1.5 rounded-sm px-2 py-[9px] text-caption disabled:cursor-default ${
                      { done: 'bg-success-bg font-medium text-success', current: 'bg-primary font-semibold text-white', upcoming: 'bg-neutral-tint font-medium text-ink-2' }[state]
                    }`}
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
          </Card>

          {open ? (
            <div className="flex flex-col gap-2">
              <div className="flex gap-2.5">
                <Button size="lg" className="flex-1" onClick={confirm} disabled={saving || analyzing}>
                  {saving ? t('common.saving') : t('categorization.save')}
                </Button>
                <Button
                  size="lg"
                  variant="secondary"
                  disabled={!ai || saving}
                  onClick={() => setChoice(aiChoice(detail, choice))}
                  title={t('categorization.resetTitle')}
                >
                  {t('categorization.reset')}
                </Button>
              </div>
              {correcting && (
                <p className="text-caption text-warning">{t('categorization.correcting')}</p>
              )}
            </div>
          ) : (
            // a cancelled case has its own banner in the case panel
            detail.status !== 'anuluar' && <Alert tone="teal">{t('categorization.closed')}</Alert>
          )}
        </div>
      </div>
    </AppShell>
  )
}
