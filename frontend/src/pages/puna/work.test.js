import { describe, expect, it } from 'vitest'
import i18n from '../../i18n'
import { articleChanges, articleReasons, canFindArticles, decisionStatuses, decisionStep, nextStep, procesverbalStep } from './work'

const t = i18n.getFixedT('sq')

describe('"Gjej nenin" (STEP 40)', () => {
  it('saves only what changed', () => {
    expect(articleChanges([241, 12], new Set([12, 300, 7]))).toEqual({ add: [7, 300], remove: [241] })
    expect(articleChanges([], [])).toEqual({ add: [], remove: [] })
  })

  it('says why each article is proposed, in every language', () => {
    const row = { nenkategoria: 'Tregje', subjekti: 'Personi fizik', gjoba: '50 €', perputhje_e_dobet: false }
    const reasons = articleReasons(t, row, { nenkategoria: 'Tregje' })
    expect(reasons).toHaveLength(4)
    expect(reasons.join(' ')).toContain('Personi fizik')
    expect(reasons.join(' ')).toContain('50 €')
    expect(articleReasons(t, { ...row, nenkategoria: 'Ujësjellës', perputhje_e_dobet: true }, { nenkategoria: 'Tregje' })).toHaveLength(3)
    for (const language of ['sq', 'en', 'sr']) {
      const lt = i18n.getFixedT(language)
      for (const text of [...articleReasons(lt, { ...row, denimi_i_pasigurt: true }, { nenkategoria: 'Tregje' }), ...articleReasons(lt, { confirmedOnly: true })]) {
        expect(text, language).not.toMatch(/work\./)
      }
    }
  })

  it('is offered while the articles can still change', () => {
    expect(canFindArticles({ status: 'caktuar' })).toBe(true)
    expect(canFindArticles({ status: 'caktuar', procesverbal_status: 'draft' })).toBe(true)
    expect(canFindArticles({ status: 'procesverbal', procesverbal_status: 'perfunduar' })).toBe(false)
    expect(canFindArticles({ status: 'caktuar', anulim_kerkuar: { arsyeja: 'x' } })).toBe(false)
  })
})

describe('the next step of a request', () => {
  it('"Krijo procesverbal", then "Vazhdo", then "Hap"', () => {
    expect(procesverbalStep({ status: 'caktuar' })).toBe('create')
    expect(procesverbalStep({ status: 'per_caktim' })).toBe(null)
    expect(procesverbalStep({ status: 'caktuar', anulim_kerkuar: true })).toBe(null) // the director decides first
    expect(procesverbalStep({ status: 'caktuar', procesverbal_id: 5, procesverbal_status: 'draft' })).toBe('continue')
    expect(procesverbalStep({ status: 'procesverbal', procesverbal_id: 5, procesverbal_status: 'perfunduar' })).toBe('open')
  })

  it('articles → procesverbal → confirm → decision → done', () => {
    expect(nextStep({ nenet_numri: 0 })).toBe('articles')
    expect(nextStep({ nenet_numri: 2 })).toBe('procesverbal')
    expect(nextStep({ procesverbal_id: 1, procesverbal_status: 'draft' })).toBe('confirm')
    expect(nextStep({ procesverbal_id: 1, procesverbal_status: 'perfunduar', vendim_gjobe: { vendim_id: null, mungon: [] } })).toBe('decision')
    expect(nextStep({ procesverbal_id: 1, procesverbal_status: 'perfunduar', vendim_gjobe: { vendim_id: null, mungon: ['masa'] } })).toBe('done')
    expect(nextStep({ procesverbal_id: 1, procesverbal_status: 'perfunduar', vendim_gjobe: { vendim_id: 3, mungon: [] } })).toBe('done')
  })
})

describe('"Krijo vendim" on the procesverbal list', () => {
  const row = (state, status = 'perfunduar') => ({ status, vendim_gjobe: state })
  it('only on a confirmed procesverbal with a fine', () => {
    expect(decisionStep(row({ vendim_id: null, mungon: [] }))).toBe('create')
    expect(decisionStep(row({ vendim_id: 9, statusi: 'draft', mungon: [] }))).toBe('open')
    expect(decisionStep(row({ vendim_id: null, mungon: ['masa'] }))).toBe(null) // no fine measure: no button
    expect(decisionStep(row({ vendim_id: null, mungon: ['neni'] }))).toBe('blocked')
    expect(decisionStep(row({ vendim_id: null, mungon: ['procesverbali'] }, 'draft'))).toBe(null)
  })

  it('the director is never offered "Krijo vendim" for a draft only its inspectors see', () => {
    // the server hides a draft decision's id from the director (STEP 40) but keeps its status
    expect(decisionStep({ status: 'perfunduar', vendim_gjobe: { vendim_id: null, statusi: 'draft', mungon: [] } })).toBe('inProgress')
  })

  it('a paid decision also counts as "paguar"', () => {
    expect(decisionStatuses({ statusi: 'leshuar', paguar_data: '2026-12-20' })).toEqual(['leshuar', 'paguar'])
    expect(decisionStatuses({ statusi: 'anuluar' })).toEqual(['anuluar'])
  })
})
