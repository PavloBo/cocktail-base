import { useTranslation } from 'react-i18next'
import { useDocumentTitle } from '../lib/useDocumentTitle'

type TitleKey = 'nav.cocktails' | 'nav.ingredients' | 'nav.bar'

/** Заглушка для разделов следующих этапов. */
export function ComingSoonPage({ titleKey }: { titleKey: TitleKey }) {
  const { t } = useTranslation()
  useDocumentTitle(t(titleKey))

  return (
    <div className="mx-auto max-w-md py-16 text-center">
      <h1 className="text-3xl font-semibold">{t(titleKey)}</h1>
      <p className="mt-3 font-medium">{t('comingSoon.title')}</p>
      <p className="mt-1 text-muted">{t('comingSoon.text')}</p>
    </div>
  )
}
