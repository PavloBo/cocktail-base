import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useAgeGate } from '../age-gate/context'
import { useLanguage } from '../i18n/useLanguage'
import { apiGet, type Page, type QueryParams } from './client'
import type {
  Category,
  CocktailDetail,
  CocktailSummary,
  IngredientDetail,
  IngredientSummary,
  ReferenceItem,
  SearchResult,
  Tag,
} from './types'

/**
 * Хуки запросов каталога. Язык и согласие 18+ входят в ключ кеша: после
 * подтверждения возраста или смены языка данные перезапрашиваются.
 */
function useCatalogQuery<T>(
  name: string,
  path: string,
  params: QueryParams = {},
  { enabled = true, keepPrevious = false } = {},
) {
  const language = useLanguage()
  const { includeAlcoholic } = useAgeGate()
  const allParams = { ...params, include_alcoholic: includeAlcoholic }
  return useQuery({
    queryKey: [name, path, language, allParams],
    queryFn: ({ signal }) => apiGet<T>(path, { params: allParams, language, signal }),
    enabled,
    placeholderData: keepPrevious ? keepPreviousData : undefined,
  })
}

export interface CocktailListParams {
  q?: string
  alcoholic?: boolean
  abv_min?: number
  abv_max?: number
  tag?: string[]
  glass?: string[]
  method?: string[]
  difficulty?: number[]
  ingredient?: string[]
  sort?: string
  page?: number
  page_size?: number
}

export function useCocktails(params: CocktailListParams) {
  return useCatalogQuery<Page<CocktailSummary>>(
    'cocktails',
    '/cocktails',
    { ...params },
    { keepPrevious: true },
  )
}

export function useCocktail(slug: string) {
  return useCatalogQuery<CocktailDetail>('cocktail', `/cocktails/${encodeURIComponent(slug)}`)
}

export function useIngredients(params: {
  category?: string[]
  alcoholic?: boolean
  page?: number
  page_size?: number
}) {
  return useCatalogQuery<Page<IngredientSummary>>(
    'ingredients',
    '/ingredients',
    { ...params },
    { keepPrevious: true },
  )
}

export function useIngredient(slug: string) {
  return useCatalogQuery<IngredientDetail>('ingredient', `/ingredients/${encodeURIComponent(slug)}`)
}

export function useSearch(q: string) {
  const trimmed = q.trim()
  return useCatalogQuery<SearchResult>(
    'search',
    '/search',
    { q: trimmed, limit: 5 },
    { enabled: trimmed.length >= 2, keepPrevious: true },
  )
}

export function useTags() {
  return useCatalogQuery<Tag[]>('tags', '/tags')
}

export function useGlasses() {
  return useCatalogQuery<ReferenceItem[]>('glasses', '/glasses')
}

export function useMethods() {
  return useCatalogQuery<ReferenceItem[]>('methods', '/methods')
}

export function useCategories() {
  return useCatalogQuery<Category[]>('categories', '/ingredient-categories')
}
