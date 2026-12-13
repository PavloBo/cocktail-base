import { useEffect, useRef } from 'react'
import type { CatalogFilters } from '../catalog/filters'
import { filtersToSearchParams } from '../catalog/filters'
import { track, type FilterName } from './track'

const PARAM_TO_FILTER: Record<string, FilterName> = {
  alcoholic: 'alcoholic',
  strength: 'strength',
  tag: 'tag',
  glass: 'glass',
  method: 'method',
  difficulty: 'difficulty',
  ingredient: 'ingredient',
  sort: 'sort',
}

/** Поиск считается, когда посетитель перестал печатать: недонабранные слова — не запросы. */
export const SEARCH_SETTLE_MS = 1500

/**
 * Статистика каталога: поиск (запрос и число результатов — когда ответ пришёл и
 * запрос простоял {@link SEARCH_SETTLE_MS}) и
 * применённые фильтры (только их названия, без значений). Каждое — один раз на
 * новое состояние: перелистывание страниц и повторные рендеры не считаются.
 */
export function useCatalogTracking(filters: CatalogFilters, total: number | undefined): void {
  const lastSearch = useRef<string | null>(null)
  const lastFilters = useRef<string | null>(null)
  const query = filters.q.trim()

  useEffect(() => {
    if (!query) {
      lastSearch.current = null // очистили поиск — тот же запрос потом снова считается
      return
    }
    if (total === undefined || lastSearch.current === query) return
    const timer = window.setTimeout(() => {
      lastSearch.current = query
      track({ type: 'search', query, results: total })
    }, SEARCH_SETTLE_MS)
    return () => window.clearTimeout(timer)
  }, [query, total])

  const params = filtersToSearchParams({ ...filters, q: '', page: 1 })
  params.delete('q')
  params.delete('page')
  const key = params.toString()
  useEffect(() => {
    if (lastFilters.current === null) {
      // Первое состояние — это пришедшая ссылка, а не действие посетителя… если только
      // фильтров в ней нет: тогда первое изменение уже будет действием.
      lastFilters.current = key
      if (key) return
    }
    if (!key || lastFilters.current === key) return
    lastFilters.current = key
    const names = [...new Set([...new URLSearchParams(key).keys()])]
      .map((name) => PARAM_TO_FILTER[name])
      .filter((name): name is FilterName => name !== undefined)
    if (names.length > 0) track({ type: 'filter', filters: names })
  }, [key])
}
