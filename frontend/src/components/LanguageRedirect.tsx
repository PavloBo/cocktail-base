import { Navigate, useLocation } from 'react-router'
import { detectLanguage } from '../i18n/languages'

/** «/» → «/ru» (или сохранённый язык, или язык браузера). */
export function LanguageRedirect() {
  const { search } = useLocation()
  return <Navigate to={`/${detectLanguage()}${search}`} replace />
}
