import { useEffect, useId, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router'
import { AgeGated } from '../age-gate/AgeGated'
import { useAgeGate } from '../age-gate/context'
import { useCatalogTracking } from '../analytics/useCatalogTracking'
import { useCocktails, useIngredients } from '../api/catalog'
import { AlcoholHiddenNotice } from '../components/AlcoholHiddenNotice'
import { CocktailGrid } from '../components/CocktailCard'
import { Pagination } from '../components/Pagination'
import { PageOutOfRange } from '../components/PageOutOfRange'
import { isOutOfRange } from '../lib/pagination'
import { CardsSkeleton, LoadError } from '../components/QueryState'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { FilterPanel } from './FilterPanel'
import {
  EMPTY_FILTERS,
  effectiveSort,
  filtersToApiParams,
  filtersToSearchParams,
  hasActiveFilters,
  hasQuery,
  PAGE_SIZE,
  parseFilters,
  type CatalogFilters,
  type Sort,
} from './filters'
import { IngredientChip } from './IngredientChip'

export function CatalogPage() {
  const { t } = useTranslation()
  useDocumentTitle(t('catalog.title'))
  const [searchParams, setSearchParams] = useSearchParams()
  const filters = parseFilters(searchParams)
  const { includeAlcoholic } = useAgeGate()
  // «Только алкогольные» без 18+ — заведомо пусто: не спрашиваем, показываем гейт.
  const wantsAlcoholOnly = filters.alcoholic === true && !includeAlcoholic
  const cocktails = useCocktails(filtersToApiParams(filters), { enabled: !wantsAlcoholOnly })
  useCatalogTracking(
    filters,
    cocktails.data && !cocktails.isPlaceholderData ? cocktails.data.total : undefined,
  )
  // Названия для чипов ингредиентов — одним лёгким запросом списка.
  const chips = useIngredients(
    { slug: filters.ingredients, page_size: 10 },
    { enabled: filters.ingredients.length > 0, keepPrevious: false },
  )
  const chipNames = new Map((chips.data?.items ?? []).map((item) => [item.slug, item.name]))
  const [showFilters, setShowFilters] = useState(false)
  const ids = { search: useId(), sort: useId(), panel: useId() }

  // Поле поиска: печатаем свободно, в URL — с задержкой и без засорения истории.
  // Если q в URL поменялся извне (поиск в шапке, «назад»), поле подхватывает его.
  const [draft, setDraft] = useState({ text: filters.q, source: filters.q })
  if (draft.source !== filters.q) {
    setDraft({ text: draft.text.trim() === filters.q ? draft.text : filters.q, source: filters.q })
  }
  const timer = useRef<number | undefined>(undefined)
  useEffect(() => () => window.clearTimeout(timer.current), [])
  const onQueryChange = (text: string) => {
    setDraft((current) => ({ ...current, text }))
    window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => {
      setSearchParams(
        (current) => filtersToSearchParams({ ...parseFilters(current), q: text, page: 1 }),
        { replace: true },
      )
    }, 300)
  }

  /** Записывает фильтры в URL. Набранный, но ещё не отправленный текст поиска
   * уходит вместе с ними — иначе таймер потом перезапишет страницу или фильтр. */
  const commit = (next: Partial<CatalogFilters>, { replace = false } = {}) => {
    window.clearTimeout(timer.current)
    setSearchParams(filtersToSearchParams({ ...filters, q: draft.text, ...next }), { replace })
  }
  // Любая смена фильтра возвращает на первую страницу.
  const update = (next: Partial<CatalogFilters>) => commit({ page: 1, ...next })
  const goToPage = (page: number, options?: { replace?: boolean }) => {
    commit({ page }, options)
    window.scrollTo({ top: 0 })
  }

  const pageCount = cocktails.data ? Math.ceil(cocktails.data.total / PAGE_SIZE) : 0
  const sort = effectiveSort(filters)
  const sorts: Sort[] = hasQuery(filters)
    ? ['relevance', 'popular', 'name', 'newest']
    : ['popular', 'name', 'newest']

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <h1 className="text-3xl font-semibold tracking-tight">{t('catalog.title')}</h1>
        {cocktails.data && !wantsAlcoholOnly && (
          <p className="text-muted" aria-live="polite">
            {t('catalog.results', { count: cocktails.data.total })}
          </p>
        )}
      </div>

      <div className="mt-2">
        <AlcoholHiddenNotice />
      </div>

      <div className="mt-6 flex flex-wrap items-end gap-3">
        <div className="flex min-w-56 flex-1 flex-col gap-1">
          <label htmlFor={ids.search} className="text-sm text-muted">
            {t('catalog.searchLabel')}
          </label>
          <input
            id={ids.search}
            type="search"
            value={draft.text}
            maxLength={100}
            onChange={(event) => onQueryChange(event.target.value)}
            placeholder={t('catalog.searchPlaceholder')}
            className="rounded-full border border-input-border bg-surface px-4 py-2"
          />
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor={ids.sort} className="text-sm text-muted">
            {t('catalog.sort')}
          </label>
          <select
            id={ids.sort}
            value={sort}
            onChange={(event) => update({ sort: event.target.value as Sort })}
            className="rounded-full border border-input-border bg-surface px-4 py-2"
          >
            {sorts.map((value) => (
              <option key={value} value={value}>
                {t(`catalog.sort${value[0].toUpperCase()}${value.slice(1)}` as 'catalog.sortName')}
              </option>
            ))}
          </select>
        </div>
        <button
          type="button"
          className="btn btn-secondary md:hidden"
          aria-expanded={showFilters}
          aria-controls={ids.panel}
          onClick={() => setShowFilters((value) => !value)}
        >
          {t('catalog.filters')}
        </button>
      </div>

      {filters.ingredients.length > 0 && (
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <span className="text-sm text-muted">{t('catalog.withIngredient')}:</span>
          {filters.ingredients.map((slug) => (
            <IngredientChip
              key={slug}
              slug={slug}
              name={chipNames.get(slug)}
              onRemove={() =>
                update({ ingredients: filters.ingredients.filter((s) => s !== slug) })
              }
            />
          ))}
        </div>
      )}

      <div className="mt-6 grid gap-8 md:grid-cols-[16rem_1fr]">
        <aside
          id={ids.panel}
          aria-label={t('catalog.filters')}
          className={`${showFilters ? '' : 'hidden'} md:block`}
        >
          <FilterPanel filters={filters} onChange={update} />
          {hasActiveFilters(filters) && (
            <button
              type="button"
              className="link mt-4 text-sm"
              onClick={() => {
                window.clearTimeout(timer.current)
                setDraft({ text: '', source: '' })
                setSearchParams(filtersToSearchParams(EMPTY_FILTERS))
              }}
            >
              {t('catalog.reset')}
            </button>
          )}
        </aside>

        <section aria-label={t('catalog.title')}>
          {wantsAlcoholOnly ? (
            <AgeGated isAlcoholic>{null}</AgeGated>
          ) : cocktails.isPending ? (
            <CardsSkeleton />
          ) : cocktails.isError ? (
            <LoadError onRetry={() => void cocktails.refetch()} />
          ) : isOutOfRange(cocktails.data, filters.page) ? (
            <PageOutOfRange onFirst={() => goToPage(1, { replace: true })} />
          ) : cocktails.data.items.length === 0 ? (
            <p className="py-12 text-center text-muted">{t('catalog.empty')}</p>
          ) : (
            <div className={cocktails.isPlaceholderData ? 'opacity-60 transition-opacity' : ''}>
              <CocktailGrid cocktails={cocktails.data.items} headingLevel={2} />
              <Pagination page={filters.page} pageCount={pageCount} onChange={goToPage} />
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
