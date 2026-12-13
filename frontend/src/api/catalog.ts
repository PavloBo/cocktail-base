import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useAgeGate } from '../age-gate/context'
import { useSession } from '../auth/session'
import { useLanguage } from '../i18n/useLanguage'
import { apiGet, apiPost, type Page, type QueryParams } from './client'

/** Как SEARCH_MIN_LENGTH в API: короче — не ищем. */
export const MIN_QUERY_LENGTH = 2
import type {
  Category,
  CocktailDetail,
  CocktailSummary,
  IngredientDetail,
  IngredientSummary,
  MatchResult,
  ReferenceItem,
  SearchResult,
  Tag,
} from './types'

/**
 * Кто смотрит — для ответов, где вошедшему видны и его рецепты и ингредиенты
 * (карточки, список ингредиентов, подбор). Пока сессия неизвестна, такие запросы
 * ждут: иначе своя карточка сперва показала бы «не найдено». Id входит в ключ
 * кеша, чтобы чужое не досталось следующему вошедшему в этой вкладке.
 */
function useViewer() {
  const session = useSession()
  return {
    ready: !session.isPending,
    id: session.data?.user?.id ?? null,
    admin: session.data?.user?.role === 'admin',
  }
}

/**
 * Хуки запросов каталога. Язык и согласие 18+ входят в ключ кеша: после
 * подтверждения возраста или смены языка данные перезапрашиваются.
 */
function useCatalogQuery<T>(
  name: string,
  path: string,
  params: QueryParams = {},
  {
    enabled = true,
    keepPrevious = false,
    perViewer = false,
    staleTime = undefined as number | undefined,
    reference = false,
  } = {},
) {
  const language = useLanguage()
  const { includeAlcoholic } = useAgeGate()
  const viewer = useViewer()
  const allParams = { ...params, include_alcoholic: includeAlcoholic }
  return useQuery({
    // У справочника админ — отдельная запись кеша: как только сессия известна,
    // он получает свежий ответ, а не сохранённый браузером.
    queryKey: perViewer
      ? [name, path, language, allParams, viewer.id]
      : reference
        ? [name, path, language, allParams, viewer.admin]
        : [name, path, language, allParams],
    queryFn: ({ signal }) =>
      apiGet<T>(path, {
        params: allParams,
        language,
        signal,
        viewer: perViewer ? viewer.id : null,
        // Справочники браузер держит в HTTP-кеше 5 минут (Cache-Control сервера).
        // Админ их правит и должен видеть правку сразу — ему мимо кеша.
        cache: reference && viewer.admin ? 'no-cache' : undefined,
      }),
    enabled: enabled && (!perViewer || viewer.ready),
    placeholderData: keepPrevious ? keepPreviousData : undefined,
    staleTime,
  })
}

/** Справочники меняются только из админки: не перезапрашивать их на каждой странице. */
const REFERENCE = { staleTime: 10 * 60_000, reference: true }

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

export function useCocktails(params: CocktailListParams, { enabled = true } = {}) {
  return useCatalogQuery<Page<CocktailSummary>>(
    'cocktails',
    '/cocktails',
    { ...params },
    { enabled, keepPrevious: true },
  )
}

export function useCocktail(slug: string) {
  return useCatalogQuery<CocktailDetail>(
    'cocktail',
    `/cocktails/${encodeURIComponent(slug)}`,
    {},
    { perViewer: true },
  )
}

export function useIngredients(
  params: {
    category?: string[]
    slug?: readonly string[]
    basic?: boolean
    q?: string
    alcoholic?: boolean
    page?: number
    page_size?: number
  },
  { enabled = true, keepPrevious = true } = {},
) {
  return useCatalogQuery<Page<IngredientSummary>>(
    'ingredients',
    '/ingredients',
    { ...params },
    { enabled, keepPrevious, perViewer: true },
  )
}

export function useIngredient(slug: string) {
  return useCatalogQuery<IngredientDetail>(
    'ingredient',
    `/ingredients/${encodeURIComponent(slug)}`,
    {},
    { perViewer: true },
  )
}

export function useSearch(q: string) {
  const trimmed = q.trim()
  return useCatalogQuery<SearchResult>(
    'search',
    '/search',
    { q: trimmed, limit: 5 },
    { enabled: trimmed.length >= MIN_QUERY_LENGTH, keepPrevious: true },
  )
}

export function useTags() {
  return useCatalogQuery<Tag[]>('tags', '/tags', {}, REFERENCE)
}

export function useGlasses() {
  return useCatalogQuery<ReferenceItem[]>('glasses', '/glasses', {}, REFERENCE)
}

export function useMethods() {
  return useCatalogQuery<ReferenceItem[]>('methods', '/methods', {}, REFERENCE)
}

export function useCategories() {
  return useCatalogQuery<Category[]>('categories', '/ingredient-categories', {}, REFERENCE)
}

export interface MatchPage extends Page<MatchResult> {
  /** Сколько коктейлей без 0, 1, 2 ингредиентов (индекс — число недостающих). */
  counts: number[]
}

export interface MatchParams {
  maxMissing?: number
  /** Только группа с ровно таким числом недостающих. */
  missing?: number
  page?: number
  pageSize?: number
}

/** Подбор по бару (POST /match). Пустой бар не запрашивается. */
export function useMatch(
  bar: readonly string[],
  { maxMissing = 2, missing, page = 1, pageSize = 24 }: MatchParams = {},
) {
  const language = useLanguage()
  const { includeAlcoholic } = useAgeGate()
  const viewer = useViewer()
  const ingredients = [...bar].sort()
  const params = { include_alcoholic: includeAlcoholic, page, page_size: pageSize }
  const body = { ingredients, max_missing: maxMissing, missing }
  return useQuery({
    // Вошедшему подбираются и его рецепты.
    queryKey: ['match', language, params, body, viewer.id],
    queryFn: ({ signal }) =>
      apiPost<MatchPage>('/match', body, { params, language, signal, viewer: viewer.id }),
    enabled: ingredients.length > 0 && viewer.ready,
    placeholderData: keepPreviousData,
  })
}
