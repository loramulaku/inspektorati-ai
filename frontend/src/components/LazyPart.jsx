import { Component, Suspense } from 'react'
import { RotateCw } from 'lucide-react'
import i18n from '../i18n'
import { Button } from './ui'

/* A part of a page whose code is loaded on demand (the map, STEP 32): its spinner while it loads,
   and a message with "Provo përsëri" if the code cannot be loaded (the server was restarted or
   updated, the connection dropped) — never a blank page. The browser remembers a failed module, so
   trying again reloads the page. */

class LoadBoundary extends Component {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <div className="m-auto flex max-w-[420px] flex-col items-center gap-3 px-4 py-10 text-center" role="alert" data-testid="part-load-error">
        <p className="text-meta text-ink-2">{i18n.t('common.partLoadError')}</p>
        <Button size="sm" onClick={() => window.location.reload()} data-testid="part-load-retry">
          <RotateCw size={15} aria-hidden="true" /> {i18n.t('map.problem.retry')}
        </Button>
      </div>
    )
  }
}

export default function LazyPart({ fallback, children }) {
  return (
    <LoadBoundary>
      <Suspense fallback={fallback}>{children}</Suspense>
    </LoadBoundary>
  )
}
