import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'

export function useDocumentTitle(title?: string): void {
  const { t } = useTranslation()
  const site = `${t('site.name')} — ${t('site.tagline')}`
  useEffect(() => {
    document.title = title ? `${title} — ${t('site.name')}` : site
  }, [title, site, t])
}
