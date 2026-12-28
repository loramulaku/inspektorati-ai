import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import '../i18n'
import PageHeader, { BackButton, Breadcrumb, HeaderTrail } from './PageHeader'

/* STEP 34: "←" and the breadcrumb live in the top bar on one line; the page header is only the
   title, one line on what the page is for and the actions. */

const html = (node) => renderToStaticMarkup(<MemoryRouter>{node}</MemoryRouter>)

const CRUMBS = [
  { key: 'nav.panel', to: '/drejtor' },
  { key: 'nav.assignment', to: '/drejtor/caktimi' },
  { text: 'VU-2026-0001', to: '/kerkesat/1/kategorizim' },
  { text: 'Procesverbali' },
]

describe('the top bar trail', () => {
  it('"←" is a small icon button named and titled "Kthehu", with no visible text', () => {
    const markup = html(<BackButton parent="/drejtor" />)
    expect(markup).toContain('aria-label="Kthehu"')
    expect(markup).toContain('title="Kthehu"')
    expect(markup).toContain('data-testid="kthehu"')
    expect(markup).toContain('h-9 w-9')
    expect(markup.replace(/<[^>]+>/g, '')).toBe('') // only the arrow icon
  })

  it('the breadcrumb is one line; on a phone only the last two crumbs are shown, the whole trail is the tooltip', () => {
    const markup = html(<Breadcrumb crumbs={CRUMBS} />)
    expect(markup).toContain('flex-nowrap')
    expect(markup).toContain('title="Paneli › Caktimi i kërkesave › VU-2026-0001 › Procesverbali"')
    const items = [...markup.matchAll(/<li class="([^"]*)" data-crumb="(\d)"/g)].map(([, cls, index]) => [Number(index), cls.includes('max-sm:hidden')])
    expect(items).toEqual([[0, true], [1, true], [2, false], [3, false]])
    expect(markup).toContain('aria-current="page"') // the last crumb is the current page
    expect(markup.match(/<a /g)).toHaveLength(3) // the others are links
  })

  it('a two-crumb trail shows both on a phone', () => {
    const markup = html(<Breadcrumb crumbs={CRUMBS.slice(0, 2)} />)
    expect(markup).not.toContain('max-sm:hidden')
  })

  it('the trail holds "←" and the breadcrumb; a dashboard (no parent, no crumbs) has none', () => {
    const markup = html(<HeaderTrail parent="/drejtor" crumbs={CRUMBS.slice(0, 2)} />)
    expect(markup).toContain('data-testid="kthehu"')
    expect(markup).toContain('data-testid="breadcrumb"')
    expect(html(<HeaderTrail />)).toBe('')
  })

  it('the page header is only the title, the description and the actions', () => {
    const markup = html(<PageHeader title="Caktimi i rasteve" subtitle="5 raste" actions={<button type="button">Shto</button>} />)
    expect(markup).toContain('<h1')
    expect(markup).toContain('5 raste')
    expect(markup).toContain('Shto')
    expect(markup).not.toContain('kthehu')
    expect(markup).not.toContain('breadcrumb')
  })
})
