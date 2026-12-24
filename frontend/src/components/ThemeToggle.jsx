import { Moon, Sun } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { applyTheme, storedTheme } from './theme'
import { IconButton } from './ui'

/** The header's light / dark switch (STEP 37). */
export default function ThemeToggle() {
  const { t } = useTranslation()
  const [theme, setTheme] = useState(storedTheme)
  const next = theme === 'dark' ? 'light' : 'dark'
  return (
    <IconButton
      label={t(next === 'dark' ? 'nav.themeDark' : 'nav.themeLight')}
      onClick={() => {
        applyTheme(next, true)
        setTheme(next)
      }}
      aria-pressed={theme === 'dark'}
      data-testid="tema"
      data-theme={theme}
    >
      {theme === 'dark' ? <Sun size={17} aria-hidden="true" /> : <Moon size={17} aria-hidden="true" />}
    </IconButton>
  )
}
