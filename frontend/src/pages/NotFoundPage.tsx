import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { localePath, useLanguage } from '../i18n/useLanguage'
import { useDocumentTitle } from '../lib/useDocumentTitle'

export function NotFoundPage() {
  const { t } = useTranslation()
  const language = useLanguage()
  useDocumentTitle(t('notFound.title'))

  return (
    <div className="mx-auto max-w-md py-16 text-center">
      <p className="text-6xl font-semibold text-accent">404</p>
      <h1 className="mt-4 text-2xl font-semibold">{t('notFound.title')}</h1>
      <p className="mt-2 text-muted">{t('notFound.text')}</p>
      <Link to={localePath(language)} className="btn btn-primary mt-6">
        {t('notFound.home')}
      </Link>
    </div>
  )
}
