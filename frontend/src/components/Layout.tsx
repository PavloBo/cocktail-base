import { useLayoutEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { Outlet, useParams } from 'react-router'
import { detectLanguage, isLanguage } from '../i18n/languages'
import { NotFoundPage } from '../pages/NotFoundPage'
import { Footer } from './Footer'
import { Header } from './Header'

/** Оболочка всех страниц /:lang/... Неизвестный префикс языка — 404. */
export function Layout() {
  const { t, i18n } = useTranslation()
  const { lang } = useParams()
  const language = isLanguage(lang) ? lang : null

  useLayoutEffect(() => {
    const target = language ?? detectLanguage()
    if (i18n.language !== target) void i18n.changeLanguage(target)
    document.documentElement.lang = target
  }, [language, i18n])

  return (
    <div className="flex min-h-screen flex-col">
      <a href="#main" className="skip-link">
        {t('nav.skipToContent')}
      </a>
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
