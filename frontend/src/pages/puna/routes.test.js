import { describe, expect, it } from 'vitest'
import i18n from '../../i18n'
import { flowLabel, flowPath, legacyTarget } from './routes'

describe('the addresses of the main flow (STEP 40)', () => {
  it('one page per step and role', () => {
    expect(flowPath('inspektor', 'kerkesat')).toBe('/inspektor/kerkesat')
    expect(flowPath('inspektor', 'procesverbalet')).toBe('/inspektor/procesverbalet')
    expect(flowPath('drejtor', 'vendimet')).toBe('/drejtor/vendimet')
    expect(flowPath('admin', 'procesverbalet')).toBe(null)
  })

  it('the names say the director sees finished work only', () => {
    const t = i18n.getFixedT('sq')
    expect(t(flowLabel('drejtor', 'procesverbalet'))).toBe('Procesverbalet e përfunduara')
    expect(t(flowLabel('drejtor', 'vendimet'))).toBe('Vendimet e përfunduara')
    expect(t(flowLabel('drejtor', 'kerkesat'))).toBe('Caktimi i kërkesave')
    expect(t(flowLabel('inspektor', 'kerkesat'))).toBe('Kërkesat e mia')
    expect(t(flowLabel('inspektor', 'vendimet'))).toBe('Vendimet')
    for (const language of ['en', 'sr']) {
      const lt = i18n.getFixedT(language)
      for (const [role, page] of [['drejtor', 'procesverbalet'], ['drejtor', 'vendimet'], ['inspektor', 'kerkesat'], ['inspektor', 'vendimet']]) {
        expect(lt(flowLabel(role, page)), `${language} ${role} ${page}`).not.toMatch(/^nav\./)
      }
    }
  })

  it('the old addresses lead to the new pages, the search kept', () => {
    expect(legacyTarget('kerkesat', 'inspektor')).toBe('/inspektor/kerkesat')
    expect(legacyTarget('procesverbalet', 'inspektor', '?tab=perfunduar&q=bar')).toBe('/inspektor/procesverbalet?tab=perfunduar&q=bar')
    // the director has no tab of drafts any more
    expect(legacyTarget('procesverbalet', 'drejtor', '?tab=draft&q=bar')).toBe('/drejtor/procesverbalet?q=bar')
    expect(legacyTarget('vendimet', 'drejtor')).toBe('/drejtor/vendimet')
    expect(legacyTarget('anuluara', 'drejtor')).toBe('/drejtor/caktimi?tab=cancelled')
    expect(legacyTarget('anuluara', 'inspektor')).toBe(null)
    expect(legacyTarget('procesverbalet', 'admin')).toBe(null)
  })
})
