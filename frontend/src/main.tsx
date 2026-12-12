import '@fontsource-variable/inter'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './app/App'
import { initI18n } from './i18n'
import { detectLanguage, languageFromPath } from './i18n/languages'
import './index.css'
import { applyThemePreference, readThemePreference } from './theme/theme'

initI18n(languageFromPath(window.location.pathname) ?? detectLanguage())
applyThemePreference(readThemePreference())

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
