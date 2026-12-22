import { RotateCcw, Save } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import { useToast } from '../../components/Toast'
import { Alert, Button, Card, Field, Input, Loading, Textarea } from '../../components/ui'
import { dateTime } from '../../utils/date'
import { fillTemplate } from './tekst'

/* "Shablloni i vendimit për gjobë" (STEP 35, admin): the fixed texts and numbers of the fine decision —
   the account, the archive prefix, the payment / appeal days, the legal basis, the legal advice, the
   note, the distribution lines. Every save is a new version (audited); an issued decision keeps the
   version it was issued with. The layout itself is not editable. The texts are Albanian (the document is
   always Albanian); {dite_pagese} and {dite_ankese} are filled with the days. */

const TEXTS = ['baza_ligjore', 'keshilla_juridike', 'verejtja']

function toForm(values) {
  return { ...values, dite_pagese: String(values.dite_pagese), dite_ankese: String(values.dite_ankese), shperndarja: values.shperndarja.join('\n') }
}

export default function ShablloniVendimit() {
  const { t } = useTranslation()
  const toast = useToast()
  const [data, setData] = useState(null)
  const [form, setForm] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api
      .get('/admin/shablloni-vendimit')
      .then((response) => {
        setData(response.data)
        setForm(toForm(response.data.vlerat))
      })
      .catch((err) => setError(errorMessage(err)))
  }, [])

  const set = (key) => (event) => setForm((current) => ({ ...current, [key]: event.target.value }))

  async function save() {
    setBusy(true)
    setError('')
    try {
      const body = {
        ...form,
        dite_pagese: Number(form.dite_pagese),
        dite_ankese: Number(form.dite_ankese),
        shperndarja: form.shperndarja.split('\n').map((line) => line.trim()).filter(Boolean),
      }
      const response = await api.put('/admin/shablloni-vendimit', body)
      setData(response.data)
      setForm(toForm(response.data.vlerat))
      toast(t('fineTemplate.saved', { version: response.data.versioni }))
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const label = (key) => t(`fineTemplate.fields.${key}`)
  return (
    <AppShell section="nav.fineTemplate" title={t('nav.fineTemplate')} subtitle={t('fineTemplate.subtitle')}>
      {error && <Alert onClose={() => setError('')}>{error}</Alert>}
      {!form && !error && <Loading />}
      {form && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1fr)_320px] lg:items-start">
          <Card data-testid="shablloni">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-meta text-ink-2" data-testid="versioni">{t('fineTemplate.version', { version: data.versioni })}</span>
              <div className="flex-1" />
              <Button size="sm" variant="secondary" onClick={() => setForm(toForm(data.parazgjedhur))} disabled={busy} data-testid="parazgjedhur">
                <RotateCcw size={14} aria-hidden="true" />
                {t('fineTemplate.defaults')}
              </Button>
              <Button size="sm" onClick={save} disabled={busy} data-testid="ruaj-shabllonin">
                <Save size={14} aria-hidden="true" />
                {t('common.save')}
              </Button>
            </div>
            <p className="text-caption text-ink-2">{t('fineTemplate.layoutNote')}</p>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label={label('prefiksi')} htmlFor="sh-prefiksi">
                <Input id="sh-prefiksi" value={form.prefiksi} onChange={set('prefiksi')} maxLength={10} />
              </Field>
              <Field label={label('llogaria')} htmlFor="sh-llogaria">
                <Input id="sh-llogaria" value={form.llogaria} onChange={set('llogaria')} maxLength={40} />
              </Field>
              <Field label={label('dite_pagese')} htmlFor="sh-dite_pagese">
                <Input id="sh-dite_pagese" type="number" min="1" max="90" value={form.dite_pagese} onChange={set('dite_pagese')} />
              </Field>
              <Field label={label('dite_ankese')} htmlFor="sh-dite_ankese">
                <Input id="sh-dite_ankese" type="number" min="1" max="90" value={form.dite_ankese} onChange={set('dite_ankese')} />
              </Field>
            </div>
            {TEXTS.map((key) => (
              <Field key={key} label={label(key)} htmlFor={`sh-${key}`} hint={t('fineTemplate.placeholders')}>
                <Textarea id={`sh-${key}`} value={form[key]} onChange={set(key)} maxLength={2000} className="h-[110px]" />
                <span className="text-caption text-ink-2" lang="sq">
                  {fillTemplate(form[key], { dite_pagese: form.dite_pagese, dite_ankese: form.dite_ankese })}
                </span>
              </Field>
            ))}
            <Field label={label('shperndarja')} htmlFor="sh-shperndarja" hint={t('fineTemplate.distributionHint')}>
              <Textarea id="sh-shperndarja" value={form.shperndarja} onChange={set('shperndarja')} className="h-[80px]" />
            </Field>
          </Card>
          <Card data-testid="versionet">
            <h2 className="text-card-title font-bold text-ink">{t('fineTemplate.versions')}</h2>
            <ul className="flex flex-col">
              {data.versionet.map((row) => (
                <li key={row.versioni} className="flex flex-col border-b border-line py-2 last:border-b-0">
                  <span className="text-meta font-semibold text-ink">{t('fineTemplate.version', { version: row.versioni })}</span>
                  <span className="text-caption text-ink-2">
                    {dateTime(row.created_at)} · {row.krijuar_nga ? `${row.krijuar_nga.emri} ${row.krijuar_nga.mbiemri}` : t('fineTemplate.system')}
                  </span>
                </li>
              ))}
            </ul>
          </Card>
        </div>
      )}
    </AppShell>
  )
}
