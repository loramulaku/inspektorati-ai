import { Gavel } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { api, errorMessage } from '../../api/client'
import { Alert, Button, Field, Select } from '../../components/ui'
import { missingText } from './helpers'
import { SCENARIOS } from './tekst'

/* "Gjenero vendim për gjobë" (STEP 35) on a confirmed procesverbal and on its case page. Enabled only
   with a confirmed procesverbal, the measure "Gjobë" and a confirmed article; otherwise disabled, and
   its tooltip says exactly what is missing. An existing decision opens instead (one per procesverbal).
   Only an inspector of the case team generates it; the others see it once it exists. */

export default function GjeneroVendim({ procesverbalId, state, canCreate, articles = [] }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [scenario, setScenario] = useState('A')
  const [article, setArticle] = useState(articles[0]?.nr_katalogut ?? '')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  if (!state) return null
  if (state.vendim_id) {
    return (
      // ONE button (STEP 37): it opens the decision's full-screen view; the state is a quiet suffix
      <Button size="sm" variant="secondary" to={`/vendim-gjobe/${state.vendim_id}`} data-testid="hap-vendimin" data-status={state.statusi}>
        <Gavel size={15} aria-hidden="true" />
        {t('fineDecision.button.view')}
        <span className="font-medium text-ink-2">· {state.numri ?? t(`fineDecision.status.${state.statusi}`)}</span>
      </Button>
    )
  }
  if (!canCreate) return null
  const missing = state.mungon ?? []
  const tooltip = missing.length ? missingText(t, missing) : undefined

  async function generate() {
    setBusy(true)
    setError('')
    try {
      const body = { skenari: scenario, ...(article ? { nr_katalogut: Number(article) } : {}) }
      const { data } = await api.post(`/procesverbal/${procesverbalId}/vendim-gjobe`, body)
      navigate(`/vendim-gjobe/${data.id}`)
    } catch (err) {
      setError(errorMessage(err))
      setBusy(false)
    }
  }

  return (
    <>
      <span title={tooltip} data-testid="gjenero-wrap" className="inline-flex">
        <Button size="sm" onClick={() => setOpen(true)} disabled={missing.length > 0} data-testid="gjenero-vendim" data-mungon={missing.join(' ')} aria-description={tooltip}>
          <Gavel size={15} aria-hidden="true" />
          {t('fineDecision.button.generate')}
        </Button>
      </span>
      {open && (
        <div className="fixed inset-0 z-30 flex items-center justify-center bg-ink/40 px-4" onMouseDown={() => setOpen(false)}>
          <div
            role="dialog"
            aria-modal="true"
            aria-label={t('fineDecision.button.dialogTitle')}
            data-testid="dialog-gjenero"
            onMouseDown={(event) => event.stopPropagation()}
            className="flex w-full max-w-[520px] flex-col gap-3.5 rounded-card border border-line bg-surface px-5 py-[18px] shadow-xl"
          >
            <h2 className="text-card-title font-bold text-ink">{t('fineDecision.button.dialogTitle')}</h2>
            <p className="text-meta text-ink-2">{t('fineDecision.button.dialogText')}</p>
            {error && <Alert>{error}</Alert>}
            <Field label={t('fineDecision.fields.skenari')} htmlFor="gj-skenari">
              <Select id="gj-skenari" value={scenario} onChange={(event) => setScenario(event.target.value)}>
                {SCENARIOS.map((s) => (
                  <option key={s} value={s}>
                    {t(`fineDecision.scenarios.${s}`)}
                  </option>
                ))}
              </Select>
            </Field>
            {articles.length > 1 && (
              <Field label={t('fineDecision.fields.nr_katalogut')} htmlFor="gj-neni">
                <Select id="gj-neni" value={article} onChange={(event) => setArticle(event.target.value)}>
                  {articles.map((a) => (
                    <option key={a.nr_katalogut} value={a.nr_katalogut}>
                      {a.neni}
                    </option>
                  ))}
                </Select>
              </Field>
            )}
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setOpen(false)}>
                {t('common.cancel')}
              </Button>
              <Button onClick={generate} disabled={busy} data-testid="gjenero-po">
                {busy ? t('fineDecision.button.generating') : t('fineDecision.button.generate')}
              </Button>
            </div>
          </div>
        </div>
      )}
    </>
  )
}
