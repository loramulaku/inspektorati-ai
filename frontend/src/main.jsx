import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/inter' // served by the app itself (font-display: swap), never by Google
import './i18n'
import './index.css'
import App from './App.jsx'
import { applyTheme, storedTheme } from './components/theme'

applyTheme(storedTheme()) // before the first render, so a dark page never flashes white (STEP 37)

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
