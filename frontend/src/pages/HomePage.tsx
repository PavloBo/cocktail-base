import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { useAgeGate } from '../age-gate/context'
import { apiGet, type Page } from '../api/client'
import { SearchBox } from '../components/SearchBox'
import { useLanguage } from '../i18n/useLanguage'
import { useDocumentTitle } from '../lib/useDocumentTitle'

export function HomePage() {
  const { t } = useTranslation()
  const language = useLanguage()
  const { status, includeAlcoholic, requestConfirmation } = useAgeGate()
  useDocumentTitle()

  // Без подтверждения возраста API не отдаёт алкогольное — счётчик это отражает.
  const count = useQuery({
    queryKey: ['cocktails', 'count', { language, includeAlcoholic }],
    queryFn: ({ signal }) =>
      apiGet<Page<unknown>>('/cocktails', {
        params: { page_size: 1, include_alcoholic: includeAlcoholic },
        language,
        signal,
      }),
    select: (page) => page.total,
  })

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6 py-8 sm:py-16">
      <h1 className="text-4xl font-semibold tracking-tight text-balance sm:text-5xl">
        {t('home.title')}
      </h1>
      <p className="text-lg text-muted">{t('home.lead')}</p>
      <SearchBox size="large" />
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-muted">
        <span data-testid="cocktail-count" aria-live="polite">
          {count.isPending
            ? t('home.countLoading')
            : count.isError
              ? t('home.countError')
              : t('home.count', { count: count.data })}
        </span>
        {status !== 'confirmed' && (
          <>
            <span>{t('home.alcoholHidden')}</span>
            <button type="button" onClick={requestConfirmation} className="link">
              {t('home.showAlcohol')}
            </button>
          </>
        )}
      </div>
    </div>
  )
}
