import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/inter' // served by the app itself (font-display: swap), never by Google
import './i18n'
import './index.css'
import App from './App.jsx'
import { preloadFor } from './lazyPage'
import { applyTheme, storedTheme } from './components/theme'

applyTheme(storedTheme()) // before the first render, so a dark page never flashes white (STEP 37)

// a citizen's page (and the login) renders at once; a staff page waits for its chunks first, so no
// loading fallback is shown (lazyPage.js)
const CITIZEN = /^\/(?:$|kerkese|gjurmo|kycu)/
const ready = CITIZEN.test(window.location.pathname) ? Promise.resolve() : preloadFor(window.location.pathname)

ready.then(() =>
  createRoot(document.getElementById('root')).render(
    <StrictMode>
      <App />
    </StrictMode>,
  ),
)
