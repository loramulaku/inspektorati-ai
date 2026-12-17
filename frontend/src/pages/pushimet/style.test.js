import { describe, expect, it } from 'vitest'
import i18n from '../../i18n'
import { noteText } from './style'

describe('the note of a leave', () => {
  const late = { verejtje: 'Kthim me vonesë: 2 ditë' }

  it('the automatic late note follows the chosen language (it stayed in Albanian before)', () => {
    expect(noteText(i18n.getFixedT('sq'), late)).toBe('Kthim me vonesë: 2 ditë')
    expect(noteText(i18n.getFixedT('en'), late)).toBe('Late return: 2 days')
    expect(noteText(i18n.getFixedT('en'), { verejtje: 'Kthim me vonesë: 1 ditë' })).toBe('Late return: 1 day')
    expect(noteText(i18n.getFixedT('sr'), late)).toBe('Povratak sa zakašnjenjem: 2 dana')
  })

  it("a director's own note is shown as written", () => {
    expect(noteText(i18n.getFixedT('en'), { verejtje: 'Pa njoftim paraprak' })).toBe('Pa njoftim paraprak')
    expect(noteText(i18n.getFixedT('en'), { verejtje: null })).toBeNull()
  })
})
