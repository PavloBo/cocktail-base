import { useEffect, useId, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router'
import { AgeGated } from '../age-gate/AgeGated'
import { useAgeGate } from '../age-gate/context'
import { useCocktails } from '../api/catalog'
import { AlcoholHiddenNotice } from '../components/AlcoholHiddenNotice'
import { CocktailGrid } from '../components/CocktailCard'
import { Pagination } from '../components/Pagination'
import { Loading, LoadError } from '../components/QueryState'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { FilterPanel } from './FilterPanel'
import {
  EMPTY_FILTERS,
  effectiveSort,
  filtersToApiParams,
  filtersToSearchParams,
  hasActiveFilters,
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
  const cocktails = useCocktails(filtersToApiParams(filters))
  const [showFilters, setShowFilters] = useState(false)
  const ids = { search: useId(), sort: useId(), panel: useId() }

  const update = (next: Partial<CatalogFilters>, { replace = false } = {}) => {
    // Любая смена фильтра возвращает на первую страницу.
    setSearchParams(filtersToSearchParams({ ...filters, page: 1, ...next }), { replace })
  }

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

  const pageCount = cocktails.data ? Math.ceil(cocktails.data.total / PAGE_SIZE) : 0
  const sort = effectiveSort(filters)
  const sorts: Sort[] =
    filters.q.trim().length >= 2
      ? ['relevance', 'popular', 'name', 'newest']
      : ['popular', 'name', 'newest']
  const wantsAlcoholOnly = filters.alcoholic === true && !includeAlcoholic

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
          <FilterPanel filters={filters} onChange={(next) => update(next)} />
          {hasActiveFilters(filters) && (
            <button
              type="button"
              className="link mt-4 text-sm"
              onClick={() => {
                window.clearTimeout(timer.current)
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
            <Loading />
          ) : cocktails.isError ? (
            <LoadError onRetry={() => void cocktails.refetch()} />
          ) : cocktails.data.items.length === 0 ? (
            <p className="py-12 text-center text-muted">{t('catalog.empty')}</p>
          ) : (
            <div className={cocktails.isPlaceholderData ? 'opacity-60 transition-opacity' : ''}>
              <CocktailGrid cocktails={cocktails.data.items} />
              <Pagination
                page={filters.page}
                pageCount={pageCount}
                onChange={(page) => {
                  setSearchParams(filtersToSearchParams({ ...filters, page }))
                  window.scrollTo({ top: 0 })
                }}
              />
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
