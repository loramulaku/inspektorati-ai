import { describe, expect, it } from 'vitest'
import { fileSize, galleryStep } from './files'

describe('the request gallery (STEP 42)', () => {
  it('names a file size the way the page shows it', () => {
    expect(fileSize(2048)).toBe('2 KB')
    expect(fileSize(300)).toBe('1 KB') // never "0 KB"
    expect(fileSize(3.2 * 1024 * 1024)).toBe('3,2 MB')
    expect(fileSize(0)).toBe('')
    expect(fileSize(undefined)).toBe('')
  })

  it('moves to the next and the previous photo, going round at both ends', () => {
    expect(galleryStep(0, 1, 3)).toBe(1)
    expect(galleryStep(2, 1, 3)).toBe(0)
    expect(galleryStep(0, -1, 3)).toBe(2)
    expect(galleryStep(0, 1, 1)).toBe(0)
    expect(galleryStep(0, 1, 0)).toBe(0)
  })
})
