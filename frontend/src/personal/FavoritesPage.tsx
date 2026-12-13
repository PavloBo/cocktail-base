import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router'
import { useSession } from '../auth/session'
import { AlcoholHiddenNotice } from '../components/AlcoholHiddenNotice'
import { CocktailGrid } from '../components/CocktailCard'
import { Pagination } from '../components/Pagination'
import { CardsSkeleton, Loading, LoadError } from '../components/QueryState'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { useFavorites } from './api'
import { NeedLogin } from './NeedLogin'

export function FavoritesPage() {
  const { t } = useTranslation()
  useDocumentTitle(t('personal.favoritesTitle'))
  const session = useSession()
  const [params, setParams] = useSearchParams()
  const page = Math.max(1, Number(params.get('page')) || 1)
  const favorites = useFavorites(page)
  // Убрали последнее на странице — на первую.
  const outOfRange =
    favorites.data && !favorites.isPlaceholderData && page > 1 && favorites.data.items.length === 0
  useEffect(() => {
    if (outOfRange) setParams({}, { replace: true })
  }, [outOfRange, setParams])
  const title = (
    <h1 className="text-3xl font-semibold tracking-tight">{t('personal.favoritesTitle')}</h1>
  )

  if (session.isPending) return <Loading />
  if (!session.data?.user) return <NeedLogin title={title} />

  return (
    <div className="flex flex-col gap-6">
      {title}
      {favorites.isPending ? (
        <CardsSkeleton />
      ) : favorites.isError ? (
        <LoadError onRetry={() => void favorites.refetch()} />
      ) : (
        <>
          {favorites.data.hidden_alcoholic > 0 && <AlcoholHiddenNotice />}
          {favorites.data.total === 0 ? (
            <p className="rounded-2xl border border-dashed border-border px-4 py-10 text-center text-muted">
              {t('personal.favoritesEmpty')}
            </p>
          ) : (
            <div className={favorites.isPlaceholderData ? 'opacity-60' : ''}>
              <CocktailGrid cocktails={favorites.data.items} headingLevel={2} />
              <Pagination
                page={page}
                pageCount={Math.ceil(favorites.data.total / favorites.data.page_size)}
                onChange={(next) => setParams(next > 1 ? { page: String(next) } : {})}
              />
            </div>
          )}
        </>
      )}
    </div>
  )
}
