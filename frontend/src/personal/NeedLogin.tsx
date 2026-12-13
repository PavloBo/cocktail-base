import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useLocation } from 'react-router'
import { localePath, useLanguage } from '../i18n/useLanguage'

/** Страница только для вошедших: заголовок, пояснение и «Войти» с возвратом сюда. */
export function NeedLogin({ title }: { title: ReactNode }) {
  const { t } = useTranslation()
  const language = useLanguage()
  const { pathname, search } = useLocation()
  return (
    <div className="mx-auto flex max-w-md flex-col gap-4">
      {title}
      <p className="text-muted">{t('personal.needLogin')}</p>
      <Link
        to={localePath(language, `/login?next=${encodeURIComponent(pathname + search)}`)}
        className="btn btn-primary self-start"
      >
        {t('nav.login')}
      </Link>
    </div>
  )
}
