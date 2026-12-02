import { AlertTriangle, CheckCircle2, Sparkles } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import { Alert, Button, Card, Field, Input, Pill, Select } from '../../components/ui'
import { dateTime } from '../../utils/date'
import { formatConfidence } from './helpers'
import { MAX_DAYS, MIN_DAYS, articleLabel, initialTypeChoice, sameAsConfirmed, typeBody, typeChange } from './lloji'

/* "Lloji i parashtresës dhe afati" (STEP 26), on the request page: the AI SUGGESTS the type,
   its deadline comes from the type and its legal basis from the legal knowledge base; the
   officer confirms it or picks another type, the days stay editable. Only the confirmed
   values are the case's (the register, the report and the deadline alerts use them); until
   then the case keeps the provisional default from the citizen's own choice. */
export default function LlojiAfati({ kerkesaId, refresh }) {
  const { t } = useTranslation()
  const [data, setData] = useState(null)
  const [choice, setChoice] = useState({ lloji_id: '', afati: '' })
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    // a superseded load (React's double effect, or a new analysis) must not reset a choice made since
    let current = true
    api
      .get(`/kerkesa/${kerkesaId}/lloji`)
      .then((response) => {
        if (!current) return
        setData(response.data)
        setChoice(initialTypeChoice(response.data))
      })
      .catch((err) => current && setError(errorMessage(err)))
    return () => {
      current = false
    }
  }, [kerkesaId, refresh])

  async function confirm() {
    const body = typeBody(choice)
    if (!body) return setError(t('submissionType.daysInvalid', { min: MIN_DAYS, max: MAX_DAYS }))
    setError('')
    setNotice('')
    setSaving(true)
    try {
      const { data: saved } = await api.put(`/kerkesa/${kerkesaId}/lloji`, body)
      setData(saved)
      setChoice(initialTypeChoice(saved))
      setNotice(t('submissionType.saved'))
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  if (!data) {
    return (
      <Card data-testid="lloji-afati">
        <h2 className="text-card-title font-bold text-ink">{t('submissionType.title')}</h2>
        {error ? <Alert>{error}</Alert> : <p className="text-meta text-ink-2">{t('common.loading')}</p>}
      </Card>
    )
  }

  const { aktuali: current, sugjerimi: suggestion } = data
  const editable = data.mund_te_konfirmoje
  const basis = suggestion?.baza

  return (
    <Card data-testid="lloji-afati">
      <h2 className="text-card-title font-bold text-ink">{t('submissionType.title')}</h2>
      {error && <Alert onClose={() => setError('')}>{error}</Alert>}
      {notice && <Alert tone="green" onClose={() => setNotice('')}>{notice}</Alert>}

      <div className="flex flex-col gap-1" data-testid="lloji-aktual">
        <span className="text-eyebrow font-semibold text-ink-2 uppercase">{t('submissionType.current')}</span>
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-body font-semibold text-ink">{current.lloji?.emri ?? '—'}</span>
          {current.afati_dite && <Pill tone="teal">{t('register.days', { count: current.afati_dite })}</Pill>}
          {current.konfirmuar ? (
            <Pill tone="green">{t('submissionType.confirmed')}</Pill>
          ) : (
            <span data-testid="pa-konfirmuar">
              <Pill tone="amber">{t('submissionType.provisional')}</Pill>
            </span>
          )}
        </div>
        {current.konfirmuar && (
          <span className="text-caption text-ink-2" data-testid="konfirmuar-nga">
            {t('submissionType.confirmedBy', {
              name: current.konfirmuar_nga ? `${current.konfirmuar_nga.emri} ${current.konfirmuar_nga.mbiemri}` : '—',
              date: dateTime(current.konfirmuar_at),
            })}
          </span>
        )}
      </div>

      {suggestion ? (
        <div className="flex flex-col gap-2 rounded-item border border-line p-3" data-testid="lloji-sugjerimi">
          <div className="flex flex-wrap items-center gap-2">
            <Sparkles size={14} className="text-primary" aria-hidden="true" />
            <span className="text-meta font-semibold text-ink-2">{t('submissionType.aiSuggests')}</span>
            <div className="flex-1" />
            <span className={`text-caption font-semibold ${suggestion.verifiko ? 'text-warning' : 'text-primary'}`} data-testid="lloji-besueshmeria">
              {t('submissionType.confidence', { value: formatConfidence(suggestion.besueshmeria) })}
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-body font-bold text-ink">{suggestion.lloji.emri}</span>
            <Pill tone="teal">{t('register.days', { count: suggestion.afati_dite })}</Pill>
          </div>
          {suggestion.verifiko && (
            <div className="flex items-center gap-2 rounded-sm bg-warning-bg px-3 py-2 text-caption font-semibold text-warning" data-testid="lloji-verifiko">
              <AlertTriangle size={14} aria-hidden="true" />
              {t('submissionType.lowConfidence')}
            </div>
          )}
          <div className="flex flex-col gap-1" data-testid="baza-ligjore">
            <span className="text-caption font-semibold text-ink-2">{t('submissionType.legalBasis')}</span>
            {basis ? (
              <>
                <span className="text-meta font-semibold text-ink">
                  {articleLabel(basis)}
                  {basis.titulli && ` — ${basis.titulli}`}
                </span>
                <p className="text-caption whitespace-pre-line text-ink-2">{basis.teksti}</p>
                <span className="text-caption text-ink-2">
                  {basis.perputhja === 'e_sakte'
                    ? t('submissionType.basisExact')
                    : t('submissionType.basisByMeaning', { value: formatConfidence(basis.ngjashmeria) })}
                  {!basis.tekst_zyrtar && ` · ${t('submissionType.summaryNote')}`}
                </span>
              </>
            ) : (
              <span className="text-caption text-ink-2">{suggestion.lloji.baza_ligjore ?? '—'}</span>
            )}
          </div>
        </div>
      ) : (
        <p className="text-meta text-ink-2" data-testid="pa-sugjerim">{t('submissionType.noSuggestion')}</p>
      )}

      {data.bllokuar && <Alert tone="teal">{t('submissionType.locked')}</Alert>}
      {!editable && !data.bllokuar && <Alert tone="teal">{t('submissionType.readOnly')}</Alert>}

      {editable && (
        <div className="flex flex-col gap-3">
          <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_120px]">
            <Field label={t('submissionType.type')} htmlFor="lloji-zgjedhur">
              <Select id="lloji-zgjedhur" value={choice.lloji_id} onChange={(event) => setChoice(typeChange(data.llojet, event.target.value))}>
                <option value="" disabled>
                  {t('submissionType.chooseType')}
                </option>
                {data.llojet.map((kind) => (
                  <option key={kind.id} value={String(kind.id)}>
                    {kind.emri}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label={t('submissionType.days')} htmlFor="lloji-afati">
              <Input
                id="lloji-afati"
                type="number"
                min={MIN_DAYS}
                max={MAX_DAYS}
                value={choice.afati}
                onChange={(event) => setChoice((now) => ({ ...now, afati: event.target.value }))}
              />
            </Field>
          </div>
          <Button onClick={confirm} disabled={saving || !typeBody(choice) || sameAsConfirmed(data, choice)} data-testid="konfirmo-llojin">
            <CheckCircle2 size={15} aria-hidden="true" />
            {saving ? t('common.saving') : t('submissionType.confirm')}
          </Button>
        </div>
      )}
    </Card>
  )
}
