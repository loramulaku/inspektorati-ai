import { describe, expect, it } from 'vitest'
import { STATUS_TONES, statusTone } from '../labels'
import i18n from '../i18n'
import { backTarget, caseCrumbs, caseListPath, hasInAppHistory, panelPath } from './back'

describe('back button target (STEP 27)', () => {
  it('goes back when the user came from inside the app', () => {
    expect(hasInAppHistory({ key: 'k3x9' }, { idx: 2 })).toBe(true)
    expect(backTarget({ key: 'k3x9' }, '/inspektor/rastet', { idx: 1 })).toBe(-1)
  })

  it('goes to the parent when the page was opened by a direct link', () => {
    expect(hasInAppHistory({ key: 'default' }, { idx: 0 })).toBe(false)
    expect(backTarget({ key: 'default' }, '/inspektor/rastet', { idx: 0 })).toBe('/inspektor/rastet')
  })

  it('trusts the history index over the key (a reload or a replace keeps the key)', () => {
    expect(backTarget({ key: 'k3x9' }, '/inspektor/rastet', { idx: 0 })).toBe('/inspektor/rastet')
  })

  it('falls back to the key when there is no history index', () => {
    expect(backTarget({ key: 'k3x9' }, '/', null)).toBe(-1)
    expect(backTarget({ key: 'default' }, '/', null)).toBe('/')
    expect(backTarget(undefined, '/', null)).toBe('/')
  })

  it('knows each role’s panel and case list', () => {
    expect(panelPath('inspektor')).toBe('/inspektor')
    expect(panelPath('drejtor')).toBe('/drejtor')
    expect(panelPath('admin')).toBe('/admin')
    expect(caseListPath('inspektor')).toBe('/inspektor/rastet')
    expect(caseListPath('drejtor')).toBe('/drejtor/caktimi')
  })
})

describe('caseCrumbs', () => {
  it('ends with the request number (not a link) on the request page', () => {
    expect(caseCrumbs('inspektor', { id: 7, numri: 'VU-2026-0007' })).toEqual([
      { key: 'nav.panel', to: '/inspektor' },
      { key: 'nav.myCases', to: '/inspektor/rastet' },
      { text: 'VU-2026-0007', to: undefined },
    ])
  })

  it('links the request when a deeper page follows it', () => {
    const crumbs = caseCrumbs('drejtor', { id: 7, numri: 'VU-2026-0007' }, { text: 'Procesverbali PV-2026-0001' })
    expect(crumbs.map((c) => c.to)).toEqual(['/drejtor', '/drejtor/caktimi', '/kerkesat/7/kategorizim', undefined])
    expect(crumbs[1].key).toBe('nav.assignment')
  })
})

describe('status badges', () => {
  it('give every status of every kind a colour and a label in each language', () => {
    const labelKey = { kerkesa: 'status', procesverbal: 'procesverbal.status', rezultati: 'results', raport: 'reports.status' }
    for (const [kind, tones] of Object.entries(STATUS_TONES)) {
      for (const [code, tone] of Object.entries(tones)) {
        expect(['amber', 'teal', 'green', 'red', 'neutral']).toContain(tone)
        expect(statusTone(kind, code)).toBe(tone)
        for (const language of ['sq', 'en', 'sr']) {
          expect(i18n.exists(`${labelKey[kind]}.${code}`, { lng: language }), `${language}: ${kind}.${code}`).toBe(true)
        }
      }
    }
    expect(statusTone('kerkesa', 'unknown')).toBe('neutral')
  })
})
