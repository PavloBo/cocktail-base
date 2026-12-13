import { useMutation } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'
import { useAgeGate } from '../age-gate/context'
import { useCocktails, useMatch } from '../api/catalog'
import { apiGet } from '../api/client'
import type { CocktailDetail } from '../api/types'
import { useBar } from '../bar/useBar'
import { AlcoholHiddenNotice } from '../components/AlcoholHiddenNotice'
import { CocktailGrid } from '../components/CocktailCard'
import { CardsSkeleton, LoadError } from '../components/QueryState'
import { SearchBox } from '../components/SearchBox'
import { localePath, useLanguage } from '../i18n/useLanguage'
import { useDocumentTitle } from '../lib/useDocumentTitle'

const COLLECTION_SIZE = 8

export function HomePage() {
  const { t } = useTranslation()
  const language = useLanguage()
  const navigate = useNavigate()
  const { includeAlcoholic } = useAgeGate()
  useDocumentTitle()

  // Счётчик берём из первой подборки: total не зависит от размера страницы.
  const popular = useCocktails({ sort: 'popular', page_size: COLLECTION_SIZE })
  // Без 18+ «Популярные» и так безалкогольные — вторая подборка тогда «Новые».
  const nonAlcoholic = useCocktails(
    { alcoholic: false, sort: 'popular', page_size: COLLECTION_SIZE },
    { enabled: includeAlcoholic },
  )
  const newest = useCocktails(
    { sort: 'newest', page_size: COLLECTION_SIZE },
    { enabled: !includeAlcoholic },
  )

  const random = useMutation({
    mutationFn: () =>
      apiGet<CocktailDetail>('/cocktails/random', {
        params: { include_alcoholic: includeAlcoholic },
        language,
      }),
    onSuccess: (cocktail) => void navigate(localePath(language, `/cocktails/${cocktail.slug}`)),
  })

  return (
    <div className="flex flex-col gap-14">
      <section className="mx-auto flex w-full max-w-3xl flex-col gap-6 py-6 sm:py-12">
        <h1 className="text-4xl font-semibold tracking-tight text-balance sm:text-5xl">
          {t('home.title')}
        </h1>
        <p className="text-lg text-muted">{t('home.lead')}</p>
        <SearchBox size="large" />
        <div className="flex flex-col gap-1">
          <p className="text-muted" data-testid="cocktail-count" aria-live="polite">
            {popular.isPending
              ? t('home.countLoading')
              : popular.isError
                ? t('home.countError')
                : t('home.count', { count: popular.data.total })}
          </p>
          <AlcoholHiddenNotice />
        </div>
      </section>

      <FromMyBar />

      <Collection
        title={t('home.popular')}
        query={popular}
        more={localePath(language, '/cocktails')}
      />
      {includeAlcoholic ? (
        <Collection
          title={t('home.nonAlcoholic')}
          query={nonAlcoholic}
          more={`${localePath(language, '/cocktails')}?alcoholic=0`}
        />
      ) : (
        <Collection
          title={t('home.newest')}
          query={newest}
          more={`${localePath(language, '/cocktails')}?sort=newest`}
        />
      )}

      <section className="flex flex-col items-center gap-4 rounded-2xl border border-border bg-surface px-6 py-10 text-center">
        <h2 className="text-2xl font-semibold">{t('home.random')}</h2>
        <button
          type="button"
          className="btn btn-primary"
          disabled={random.isPending}
          onClick={() => random.mutate()}
        >
          {t('home.randomButton')}
        </button>
        {random.isError && (
          <p role="alert" className="text-sm text-muted">
            {t('common.loadError')}
          </p>
        )}
      </section>
    </div>
  )
}

function Collection({
  title,
  query,
  more,
}: {
  title: string
  query: ReturnType<typeof useCocktails>
  more: string
}) {
  const { t } = useTranslation()
  return (
    <section aria-label={title}>
      <div className="mb-4 flex items-baseline justify-between gap-4">
        <h2 className="text-2xl font-semibold">{title}</h2>
        <Link to={more} className="link">
          {t('home.showAll')}
        </Link>
      </div>
      {query.isPending ? (
        <CardsSkeleton count={4} />
      ) : query.isError ? (
        <LoadError onRetry={() => void query.refetch()} />
      ) : (
        <CocktailGrid cocktails={query.data.items} />
      )}
    </section>
  )
}

/** «Из моего бара»: что можно приготовить целиком. Без бара — приглашение его собрать. */
function FromMyBar() {
  const { t } = useTranslation()
  const language = useLanguage()
  const bar = useBar()
  const match = useMatch(bar.slugs, { maxMissing: 0, pageSize: COLLECTION_SIZE })
  const barLink = localePath(language, '/bar')
  const title = t('home.fromBar')

  if (bar.slugs.length === 0) {
    return (
      <section
        aria-label={title}
        className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-border bg-surface px-6 py-5"
      >
        <p>{t('home.fromBarStart')}</p>
        <Link to={barLink} className="btn btn-primary">
          {t('home.fromBarOpen')}
        </Link>
      </section>
    )
  }
  return (
    <section aria-label={title}>
      <div className="mb-4 flex items-baseline justify-between gap-4">
        <h2 className="text-2xl font-semibold">{title}</h2>
        <Link to={barLink} className="link">
          {t('home.fromBarOpen')}
        </Link>
      </div>
      {match.isPending ? (
        <CardsSkeleton count={4} />
      ) : match.isError ? (
        <LoadError onRetry={() => void match.refetch()} />
      ) : match.data.items.length === 0 ? (
        <p className="text-muted">{t('home.fromBarEmpty')}</p>
      ) : (
        <CocktailGrid cocktails={match.data.items.map((result) => result.cocktail)} />
      )}
    </section>
  )
}
