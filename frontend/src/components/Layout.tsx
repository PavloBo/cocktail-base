import { useLayoutEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { Navigate, Outlet, useLocation, useParams } from 'react-router'
import { useAgeGate } from '../age-gate/context'
import { PageviewTracker } from '../analytics/PageviewTracker'
import { SessionSync } from '../auth/SessionSync'
import { detectLanguage, isLanguage } from '../i18n/languages'
import { NotFoundPage } from '../pages/NotFoundPage'
import { Footer } from './Footer'
import { Header } from './Header'

/** Оболочка всех страниц /:lang/... Неизвестный префикс языка — 404. */
export function Layout() {
  const { t, i18n } = useTranslation()
  const { lang } = useParams()
  const language = isLanguage(lang) ? lang : null
  const { pathname, search, hash } = useLocation()
  const { dismiss } = useAgeGate()
  const previousPath = useRef(pathname)

  // Модалка 18+ относится к странице: при переходе закрываем её. Layout-эффект
  // выполняется раньше обычных эффектов, поэтому новая страница может открыть свою.
  useLayoutEffect(() => {
    if (previousPath.current !== pathname) dismiss()
    previousPath.current = pathname
  }, [pathname, dismiss])

  useLayoutEffect(() => {
    const target = language ?? detectLanguage()
    if (i18n.language !== target) void i18n.changeLanguage(target)
    document.documentElement.lang = target
  }, [language, i18n])

  // /RU/about → /ru/about
  const lowered = lang?.toLowerCase()
  if (!language && isLanguage(lowered)) {
    const rest = pathname.slice(1 + (lang?.length ?? 0))
    return <Navigate to={`/${lowered}${rest}${search}${hash}`} replace />
  }

  return (
    <div className="flex min-h-screen flex-col">
      <a href="#main" className="skip-link">
        {t('nav.skipToContent')}
      </a>
      <SessionSync />
      {language && <PageviewTracker />}
      <Header />
      <main
        id="main"
        tabIndex={-1}
        className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 outline-none"
      >
        {language ? <Outlet /> : <NotFoundPage />}
      </main>
      <Footer />
    </div>
  )
}
