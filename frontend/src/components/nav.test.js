import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import i18n from '../i18n'
import { isTabActive, navFor, navLinks } from './nav'

const labels = (role) => navFor(role).flatMap((g) => g.items.map((item) => i18n.getFixedT('sq')(item.label)))

describe('sidebar per role', () => {
  it('admin: Përmbledhja · Përdoruesit · Titujt · Kategoritë · Auditimi · Baza ligjore · Procesverbali (4) · Evidenca (3) · Raportet e punës', () => {
    expect(labels('admin')).toEqual([
      'Përmbledhja', 'Përdoruesit', 'Titujt', 'Kategoritë', 'Auditimi', 'Baza ligjore',
      'Llojet e inspektimit', 'Arsyet e devijimit', 'Llojet e mostrave', 'Masat', 'Vendimet për gjobë',
      'Shablloni i vendimit për gjobë',
      'Evidenca e lëndëve', 'Raporti statistikor', 'Llojet e parashtresës', 'Raportet e punës',
    ])
  })

  it('the procesverbal lists are in the admin sidebar only', () => {
    const lists = ['/admin/llojet-inspektimit', '/admin/arsyet-devijimit', '/admin/llojet-mostrave', '/admin/masat']
    expect(navLinks('admin').map((l) => l.to)).toEqual(expect.arrayContaining(lists))
    for (const role of ['drejtor', 'inspektor']) {
      expect(navLinks(role).some((l) => lists.includes(l.to)), role).toBe(false)
    }
  })

  it('drejtor (STEP 40): Paneli · Caktimi i kërkesave (4 tabs) · Procesverbalet e përfunduara · Vendimet e përfunduara · Harta · Baza ligjore · Evidenca (3) · Ekipi (4) · Njoftimet', () => {
    expect(labels('drejtor')).toEqual([
      'Paneli', 'Caktimi i kërkesave', 'Procesverbalet e përfunduara', 'Vendimet e përfunduara', 'Harta e ankesave', 'Baza ligjore',
      'Evidenca e lëndëve', 'Raporti statistikor', 'Llojet e parashtresës', 'Biseda e ekipit', 'Inspektorët', 'Pushimet', 'Raportet e punës',
      'Njoftimet',
    ])
    const assignment = navFor('drejtor')[0].items[1]
    expect(assignment.children.map((c) => i18n.getFixedT('sq')(c.label))).toEqual(['Për caktim', 'Të caktuara', 'Kërkesa për anulim', 'Të anuluara'])
    expect(navLinks('drejtor').some((l) => l.to === '/drejtor/anuluara')).toBe(false) // a tab of "Caktimi" now
  })

  it('inspektor (STEP 40): Paneli · Kërkesat e mia · Procesverbalet · Vendimet · Harta · Raportet e mia · Pushimet e mia · Biseda e ekipit · Njoftimet', () => {
    expect(labels('inspektor')).toEqual([
      'Paneli', 'Kërkesat e mia', 'Procesverbalet', 'Vendimet', 'Harta e ankesave', 'Raportet e mia', 'Pushimet e mia', 'Biseda e ekipit', 'Njoftimet',
    ])
    expect(navLinks('inspektor').slice(1, 4).map((l) => l.to)).toEqual(['/inspektor/kerkesat', '/inspektor/procesverbalet', '/inspektor/vendimet'])
  })

  it('the decisions: the admin\'s "Vendimet për gjobë", the inspector\'s "Vendimet", the director\'s finished ones; the template for the admin only', () => {
    expect(navLinks('admin').filter((l) => l.to === '/vendimet-gjobe')).toHaveLength(1)
    expect(navLinks('inspektor').filter((l) => l.to === '/inspektor/vendimet')).toHaveLength(1)
    expect(navLinks('drejtor').filter((l) => l.to === '/drejtor/vendimet')).toHaveLength(1)
    for (const role of ['drejtor', 'inspektor']) {
      expect(navLinks(role).some((l) => l.to === '/vendimet-gjobe' || l.to === '/procesverbalet'), role).toBe(false)
    }
    expect(navLinks('admin').some((l) => l.to === '/admin/shablloni-vendimit')).toBe(true)
    for (const role of ['drejtor', 'inspektor']) {
      expect(navLinks(role).some((l) => l.to === '/admin/shablloni-vendimit'), role).toBe(false)
    }
  })

  it('"Biseda e ekipit" (STEP 31) is for the director and the inspectors only, with the unread badge', () => {
    for (const role of ['drejtor', 'inspektor']) {
      const chat = navLinks(role).filter((l) => l.to === '/biseda')
      expect(chat, role).toHaveLength(1)
      expect(chat[0].badge).toBe('chat')
    }
    expect(navLinks('admin').some((l) => l.to === '/biseda')).toBe(false)
  })

  it('"Harta e ankesave" (STEP 32) is for the director and the inspectors only', () => {
    for (const role of ['drejtor', 'inspektor']) {
      expect(navLinks(role).filter((l) => l.to === '/harta'), role).toHaveLength(1)
    }
    expect(navLinks('admin').some((l) => l.to === '/harta')).toBe(false)
  })

  it('"Raportet e punës" (STEP 30) and "Raporti statistikor" (STEP 22) never share a name', () => {
    for (const role of ['drejtor', 'admin']) {
      const targets = navLinks(role).map((l) => l.to)
      expect(targets, role).toEqual(expect.arrayContaining(['/raporti', '/raportet']))
    }
    for (const language of ['sq', 'en', 'sr']) {
      const t = i18n.getFixedT(language)
      expect(t('nav.workReports'), language).not.toBe(t('nav.report'))
      expect(t('reports.title'), language).not.toBe(t('report.title'))
    }
    expect(i18n.getFixedT('sq')('nav.workReports')).toBe('Raportet e punës')
    expect(i18n.getFixedT('sq')('nav.report')).toBe('Raporti statistikor')
  })

  it('an unknown role gets nothing', () => {
    expect(navFor('qytetar')).toEqual([])
  })

  it('has no dead links: every target is a route of the app', () => {
    const app = readFileSync(new URL('../App.jsx', import.meta.url), 'utf8')
    for (const role of ['admin', 'drejtor', 'inspektor']) {
      for (const link of navLinks(role)) {
        const path = link.to.split('?')[0]
        expect(app.includes(`path="${path}"`), `${role}: ${link.to}`).toBe(true)
      }
    }
  })

  it('has no duplicate links within a role', () => {
    for (const role of ['admin', 'drejtor', 'inspektor']) {
      const targets = navLinks(role).map((l) => l.to)
      expect(new Set(targets).size).toBe(targets.length)
    }
  })

  it('every label, heading and icon exists in all three languages', () => {
    for (const role of ['admin', 'drejtor', 'inspektor']) {
      for (const group of navFor(role)) {
        for (const key of [group.heading, ...group.items.map((i) => i.label)].filter(Boolean)) {
          for (const lng of ['sq', 'en', 'sr']) expect(i18n.exists(key, { lng }), `${lng}: ${key}`).toBe(true)
        }
        for (const item of group.items) expect(item.icon, item.label).toBeTruthy()
      }
    }
  })
})

describe('isTabActive', () => {
  const tab = (name) => ({ tab: name })
  it('marks the tab from ?tab=, "Për caktim" by default, only on the Caktimi page', () => {
    expect(isTabActive(tab('assigned'), '/drejtor/caktimi', '?tab=assigned')).toBe(true)
    expect(isTabActive(tab('waiting'), '/drejtor/caktimi', '')).toBe(true)
    expect(isTabActive(tab('waiting'), '/drejtor/caktimi', '?tab=requests')).toBe(false)
    expect(isTabActive(tab('waiting'), '/drejtor', '')).toBe(false)
  })
})
