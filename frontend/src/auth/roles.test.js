import { describe, expect, it } from 'vitest'
import i18n from '../i18n'
import { ROLE_HOME, ROLES } from './roles'

describe('roles', () => {
  it('sends every role to its own dashboard', () => {
    expect(ROLE_HOME).toEqual({ inspektor: '/inspektor', drejtor: '/drejtor', admin: '/admin' })
  })

  it('has a label and a title for every role in every language', () => {
    for (const language of ['sq', 'en', 'sr']) {
      const t = i18n.getFixedT(language)
      for (const role of ROLES) {
        expect(i18n.exists(`roles.${role}`, { lng: language })).toBe(true)
        expect(i18n.exists(`roleTitles.${role}`, { lng: language })).toBe(true)
        expect(t(`roles.${role}`)).toBeTruthy()
      }
    }
    expect(i18n.getFixedT('sq')('roles.drejtor')).toBe('Drejtor')
  })
})
