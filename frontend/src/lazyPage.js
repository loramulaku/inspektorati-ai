import { createElement, lazy, useState } from 'react'

/* The staff pages, each its own chunk (STEP 37), without the wait a lazy page costs.

   React 19 holds a Suspense fallback on screen for at least ~300 ms once it has shown it, so a plain
   lazy() page made every staff page 300 ms slower to open (measured on the production build: the
   inspector's panel 56 → 384 ms). A page made here renders its module directly once it has loaded, and
   main.jsx loads the pages before the first render on a staff URL (preloadFor), so no fallback is shown;
   the citizen pages load none of this code. A page still loading falls back to lazy() (and LazyPart's
   spinner and "Provo përsëri").

   heavy: a page that carries MapLibre is loaded up front only when the URL is its own (that RegExp). */

const pages = []

export function lazyPage(load, { pick = 'default', heavy = null } = {}) {
  let loaded = null
  let loading = null
  const preload = () => {
    loading ??= load().then(
      (module) => {
        loaded = module[pick]
        return { default: loaded }
      },
      (error) => {
        loading = null // a failed chunk can be asked again (LazyPart's retry reloads anyway)
        throw error
      },
    )
    return loading
  }
  const Lazy = lazy(preload)
  function Page(props) {
    // chosen once per mount: switching from Lazy to the loaded module would remount the page
    const [Component] = useState(() => loaded ?? Lazy)
    return createElement(Component, props)
  }
  Page.preload = preload
  Page.heavy = heavy
  Page.isLoaded = () => loaded !== null
  pages.push(Page)
  return Page
}

/* The pages to load for a URL: every light page, and a heavy one only on its own URL. Never rejects. */
export function preloadFor(path, list = pages) {
  const wanted = list.filter((page) => !page.heavy || page.heavy.test(path))
  return Promise.allSettled(wanted.map((page) => page.preload()))
}

/* The staff pages in the background (the login page: the panel opens without a wait). */
export function preloadStaff() {
  return preloadFor('')
}
