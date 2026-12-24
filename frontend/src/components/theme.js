/* Light / dark (STEP 37): <html data-theme="dark"> switches the colour tokens (index.css); the choice is
   remembered in localStorage "tema". Applied in main.jsx before the first render. */
const KEY = 'tema'

export function storedTheme() {
  try {
    return localStorage.getItem(KEY) === 'dark' ? 'dark' : 'light'
  } catch {
    return 'light'
  }
}

export function applyTheme(theme, remember = false) {
  document.documentElement.dataset.theme = theme
  if (!remember) return
  try {
    localStorage.setItem(KEY, theme)
  } catch {
    // private mode: the choice lasts until the page closes
  }
}
