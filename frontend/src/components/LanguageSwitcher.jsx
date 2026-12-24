import { Check, ChevronDown, Globe } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { LANGUAGES } from '../i18n'

const TONES = {
  light: {
    button: 'border-line bg-surface text-ink-2 hover:border-line-strong hover:text-ink',
    menu: 'border-line bg-surface',
    item: 'text-ink hover:bg-sunken',
  },
  dark: {
    button: 'border-white/15 bg-white/5 text-slate-200 hover:bg-white/10',
    menu: 'border-white/10 bg-[#172036]',
    item: 'text-slate-100 hover:bg-white/10',
  },
}

/** "SQ ▾" dropdown: SQ / EN / SR. Switching re-renders the whole UI and is remembered. */
export default function LanguageSwitcher({ tone = 'light' }) {
  const { t, i18n } = useTranslation()
  const [open, setOpen] = useState(false)
  const box = useRef(null)
  const current = LANGUAGES.find((l) => l.code === i18n.resolvedLanguage) ?? LANGUAGES[0]
  const styles = TONES[tone]

  useEffect(() => {
    if (!open) return
    const close = (event) => {
      if (!box.current?.contains(event.target)) setOpen(false)
    }
    const onKey = (event) => event.key === 'Escape' && setOpen(false)
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', close)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  function choose(code) {
    i18n.changeLanguage(code)
    setOpen(false)
  }

  return (
    <div ref={box} className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={`${current.label}, ${t('language.choose')}`}
        data-testid="gjuha"
        className={`inline-flex h-9 items-center gap-1.5 rounded-sm border px-2.5 text-meta font-semibold ${styles.button}`}
      >
        <Globe size={14} strokeWidth={2} />
        {current.label}
        <ChevronDown size={14} strokeWidth={2} />
      </button>
      {open && (
        <ul role="menu" className={`absolute right-0 z-20 mt-1.5 min-w-[150px] rounded-btn border py-1 shadow-lg ${styles.menu}`}>
          {LANGUAGES.map((language) => (
            <li key={language.code}>
              <button
                type="button"
                role="menuitemradio"
                aria-checked={language.code === current.code}
                data-lang={language.code}
                onClick={() => choose(language.code)}
                className={`flex w-full items-center gap-2.5 px-3 py-2 text-left text-meta ${styles.item}`}
              >
                <span className="w-6 font-bold">{language.label}</span>
                <span className="flex-1">{language.name}</span>
                {language.code === current.code && <Check size={14} strokeWidth={2.5} />}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
