import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'
import en from './locales/en.json'
import sq from './locales/sq.json'
import sr from './locales/sr.json'

/* UI translations: Albanian (default), English, Serbian (Latin).
   Only the interface is translated; data (citizen text, AI-extracted text,
   the legal catalog) stays as it was written. The choice is remembered in
   localStorage under STORAGE_KEY. */

export const LANGUAGES = [
  { code: 'sq', label: 'SQ', name: 'Shqip', locale: 'sq-XK' },
  { code: 'en', label: 'EN', name: 'English', locale: 'en-GB' },
  { code: 'sr', label: 'SR', name: 'Srpski', locale: 'sr-Latn-RS' },
]
export const DEFAULT_LANGUAGE = 'sq'
export const STORAGE_KEY = 'gjuha'

export function savedLanguage() {
  try {
    const saved = localStorage.getItem(STORAGE_KEY)
    return LANGUAGES.some((l) => l.code === saved) ? saved : DEFAULT_LANGUAGE
  } catch {
    return DEFAULT_LANGUAGE
  }
}

function remember(language) {
  try {
    localStorage.setItem(STORAGE_KEY, language)
  } catch {
    // storage blocked: the choice lasts until the page is closed
  }
  if (typeof document !== 'undefined') document.documentElement.lang = language
}

i18n.use(initReactI18next).init({
  resources: { sq: { translation: sq }, en: { translation: en }, sr: { translation: sr } },
  lng: savedLanguage(),
  fallbackLng: DEFAULT_LANGUAGE,
  interpolation: { escapeValue: false }, // React already escapes
})
i18n.on('languageChanged', remember)
if (typeof document !== 'undefined') document.documentElement.lang = i18n.language

export default i18n
