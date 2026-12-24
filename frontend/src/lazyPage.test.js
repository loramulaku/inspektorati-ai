import { createElement, Suspense } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import { lazyPage, preloadFor } from './lazyPage'

/* STEP 37: a staff page loaded before the first render shows at once (no Suspense fallback, which React 19
   keeps on screen for ~300 ms); one not loaded yet falls back to loading as lazy() does. */

function Hello({ name }) {
  return createElement('p', null, `hello ${name}`)
}

const html = (page, props) =>
  renderToStaticMarkup(createElement(Suspense, { fallback: createElement('i', null, 'loading') }, createElement(page, props)))

describe('lazyPage', () => {
  it('renders a preloaded page at once, never the fallback', async () => {
    const load = vi.fn(() => Promise.resolve({ default: Hello }))
    const Page = lazyPage(load)
    await preloadFor('/drejtor', [Page])
    expect(Page.isLoaded()).toBe(true)
    expect(html(Page, { name: 'Ana' })).toBe('<p>hello Ana</p>')
    expect(load).toHaveBeenCalledTimes(1)
  })

  it('falls back to loading when it was not preloaded', () => {
    const Page = lazyPage(() => new Promise(() => {}))
    expect(html(Page, { name: 'Ana' })).toBe('<i>loading</i>')
  })

  it('picks a named export, and loads the module once however often it is asked', async () => {
    const load = vi.fn(() => Promise.resolve({ Other: Hello }))
    const Page = lazyPage(load, { pick: 'Other' })
    await Promise.all([Page.preload(), Page.preload(), preloadFor('/x', [Page])])
    expect(load).toHaveBeenCalledTimes(1)
    expect(html(Page, { name: 'Bo' })).toBe('<p>hello Bo</p>')
  })

  it('loads a heavy page (the map) only on its own URL', async () => {
    const light = lazyPage(vi.fn(() => Promise.resolve({ default: Hello })))
    const mapLoad = vi.fn(() => Promise.resolve({ default: Hello }))
    const map = lazyPage(mapLoad, { heavy: /^\/harta\/?$/ })
    await preloadFor('/drejtor', [light, map])
    expect(light.isLoaded()).toBe(true)
    expect(mapLoad).not.toHaveBeenCalled()
    await preloadFor('/harta/vendet-e-mesuara', [light, map])
    expect(mapLoad).not.toHaveBeenCalled()
    await preloadFor('/harta', [light, map])
    expect(mapLoad).toHaveBeenCalledTimes(1)
  })

  it('a chunk that failed is asked again, and preloadFor never rejects', async () => {
    const load = vi.fn().mockRejectedValueOnce(new Error('offline')).mockResolvedValue({ default: Hello })
    const Page = lazyPage(load)
    const [result] = await preloadFor('/drejtor', [Page])
    expect(result.status).toBe('rejected')
    expect(Page.isLoaded()).toBe(false)
    await preloadFor('/drejtor', [Page])
    expect(Page.isLoaded()).toBe(true)
    expect(load).toHaveBeenCalledTimes(2)
  })
})
