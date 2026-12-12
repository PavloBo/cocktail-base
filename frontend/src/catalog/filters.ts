import { MIN_QUERY_LENGTH, type CocktailListParams } from '../api/catalog'

// Фильтры каталога живут в URL (?q=&tag=sour&tag=classic&page=2): ссылкой можно
// поделиться, «назад» в браузере возвращает прошлый набор фильтров.

export const SORTS = ['popular', 'name', 'newest', 'relevance'] as const
export type Sort = (typeof SORTS)[number]
export const STRENGTHS = ['light', 'medium', 'strong'] as const
export type Strength = (typeof STRENGTHS)[number]
export const PAGE_SIZE = 24
const MAX_VALUES = 10 // как MAX_FILTER_VALUES в API
const SLUG = /^[a-z0-9]+(?:-[a-z0-9]+)*$/

export interface CatalogFilters {
  q: string
  alcoholic: boolean | null
  strength: Strength | null
  tags: string[]
  glasses: string[]
  methods: string[]
  difficulties: number[]
  ingredients: string[]
  sort: Sort | null
  page: number
}

export const EMPTY_FILTERS: CatalogFilters = {
  q: '',
  alcoholic: null,
  strength: null,
  tags: [],
  glasses: [],
  methods: [],
  difficulties: [],
  ingredients: [],
  sort: null,
  page: 1,
}

function slugs(params: URLSearchParams, key: string): string[] {
  return [
    ...new Set(params.getAll(key).filter((value) => SLUG.test(value) && value.length <= 100)),
  ].slice(0, MAX_VALUES)
}

/** Управляющие символы (NUL и т. п.) API отвергает — убираем их заранее. */
// eslint-disable-next-line no-control-regex
const CONTROL_CHARS = /[\u0000-\u001f\u007f]/g

export function cleanQuery(value: string): string {
  return value.replace(CONTROL_CHARS, ' ').slice(0, 100)
}

/** Разбирает URL; всё неизвестное и некорректное молча отбрасывается. */
export function parseFilters(params: URLSearchParams): CatalogFilters {
  const alcoholic = params.get('alcoholic')
  const strength = params.get('strength')
  const sort = params.get('sort')
  const page = Number(params.get('page'))
  return {
    q: cleanQuery(params.get('q') ?? ''),
    alcoholic: alcoholic === '1' ? true : alcoholic === '0' ? false : null,
    strength: STRENGTHS.includes(strength as Strength) ? (strength as Strength) : null,
    tags: slugs(params, 'tag'),
    glasses: slugs(params, 'glass'),
    methods: slugs(params, 'method'),
    difficulties: [...new Set(params.getAll('difficulty').map(Number))].filter((d) =>
      [1, 2, 3].includes(d),
    ),
    ingredients: slugs(params, 'ingredient'),
    sort: SORTS.includes(sort as Sort) ? (sort as Sort) : null,
    page: Number.isInteger(page) && page >= 1 && page <= 10_000 ? page : 1,
  }
}

export function filtersToSearchParams(filters: CatalogFilters): URLSearchParams {
  const params = new URLSearchParams()
  if (filters.q.trim()) params.set('q', filters.q.trim())
  if (filters.alcoholic !== null) params.set('alcoholic', filters.alcoholic ? '1' : '0')
  if (filters.strength) params.set('strength', filters.strength)
  for (const tag of filters.tags) params.append('tag', tag)
  for (const glass of filters.glasses) params.append('glass', glass)
  for (const method of filters.methods) params.append('method', method)
  for (const difficulty of filters.difficulties) params.append('difficulty', String(difficulty))
  for (const ingredient of filters.ingredients) params.append('ingredient', ingredient)
  if (filters.sort) params.set('sort', filters.sort)
  if (filters.page > 1) params.set('page', String(filters.page))
  return params
}

/** Сортировка по умолчанию: «по совпадению», если есть запрос, иначе «популярные». */
export function hasQuery(filters: CatalogFilters): boolean {
  return filters.q.trim().length >= MIN_QUERY_LENGTH
}

export function effectiveSort(filters: CatalogFilters): Sort {
  if (filters.sort === 'relevance' && !hasQuery(filters)) return 'popular'
  return filters.sort ?? (hasQuery(filters) ? 'relevance' : 'popular')
}

// Полуинтервалы без перекрытия: ровно 10 % — «средний», ровно 20 % — «крепкий».
// Крепость в базе — оценка с точностью до 0,1 %. «Лёгкие» — только алкогольные (> 0).
const STRENGTH_RANGES: Record<Strength, { abv_min?: number; abv_max?: number }> = {
  light: { abv_min: 0.1, abv_max: 9.99 },
  medium: { abv_min: 10, abv_max: 19.99 },
  strong: { abv_min: 20 },
}

export function filtersToApiParams(filters: CatalogFilters): CocktailListParams {
  const q = filters.q.trim()
  return {
    q: q.length >= MIN_QUERY_LENGTH ? q : undefined,
    alcoholic: filters.alcoholic ?? undefined,
    ...(filters.strength ? STRENGTH_RANGES[filters.strength] : {}),
    tag: filters.tags,
    glass: filters.glasses,
    method: filters.methods,
    difficulty: filters.difficulties,
    ingredient: filters.ingredients,
    sort: effectiveSort(filters),
    page: filters.page,
    page_size: PAGE_SIZE,
  }
}

export function hasActiveFilters(filters: CatalogFilters): boolean {
  return filtersToSearchParams({ ...filters, sort: null, page: 1 }).toString() !== ''
}

export function toggle<T>(list: T[], value: T): T[] {
  return list.includes(value)
    ? list.filter((item) => item !== value)
    : [...list, value].slice(0, MAX_VALUES)
}
