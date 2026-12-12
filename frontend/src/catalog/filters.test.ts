import { describe, expect, it } from 'vitest'
import {
  EMPTY_FILTERS,
  effectiveSort,
  filtersToApiParams,
  filtersToSearchParams,
  hasActiveFilters,
  parseFilters,
  toggle,
} from './filters'

const parse = (query: string) => parseFilters(new URLSearchParams(query))

describe('фильтры каталога в URL', () => {
  it('туда и обратно без потерь', () => {
    const query =
      'q=mojito&alcoholic=0&strength=light&tag=sour&tag=classic&glass=highball&method=shake&difficulty=1&difficulty=3&ingredient=white-rum&sort=name&page=3'
    expect(filtersToSearchParams(parse(query)).toString()).toBe(query)
  })

  it('мусор отбрасывается', () => {
    const filters = parse(
      'alcoholic=maybe&strength=nuclear&tag=Sour&tag=a%00b&tag=ok&difficulty=7&difficulty=x&sort=random&page=-2&ingredient=../etc',
    )
    expect(filters).toEqual({ ...EMPTY_FILTERS, tags: ['ok'] })
  })

  it('повторы убираются, значений не больше 10', () => {
    const many = Array.from({ length: 15 }, (_, i) => `tag=t${i}`).join('&')
    expect(parse(`${many}&tag=t0`).tags).toHaveLength(10)
    expect(parse('tag=a&tag=a').tags).toEqual(['a'])
  })

  it('пустые фильтры — пустой URL', () => {
    expect(filtersToSearchParams(EMPTY_FILTERS).toString()).toBe('')
    expect(hasActiveFilters(EMPTY_FILTERS)).toBe(false)
    expect(hasActiveFilters({ ...EMPTY_FILTERS, page: 4, sort: 'name' })).toBe(false)
    expect(hasActiveFilters({ ...EMPTY_FILTERS, methods: ['stir'] })).toBe(true)
  })
})

describe('параметры API', () => {
  it('крепость превращается в диапазон ABV', () => {
    expect(filtersToApiParams(parse('strength=medium'))).toMatchObject({ abv_min: 10, abv_max: 20 })
    expect(filtersToApiParams(parse('strength=strong'))).toMatchObject({ abv_min: 20 })
    expect(filtersToApiParams(parse('strength=light')).abv_min).toBeUndefined()
  })

  it('короткий запрос не отправляется', () => {
    expect(filtersToApiParams(parse('q=a')).q).toBeUndefined()
    expect(filtersToApiParams(parse('q=%20gin%20')).q).toBe('gin')
  })

  it('сортировка по умолчанию зависит от запроса', () => {
    expect(effectiveSort(parse(''))).toBe('popular')
    expect(effectiveSort(parse('q=gin'))).toBe('relevance')
    expect(effectiveSort(parse('q=gin&sort=name'))).toBe('name')
    expect(effectiveSort(parse('sort=relevance'))).toBe('popular')
  })
})

describe('toggle', () => {
  it('добавляет и убирает', () => {
    expect(toggle(['a'], 'b')).toEqual(['a', 'b'])
    expect(toggle(['a', 'b'], 'a')).toEqual(['b'])
  })
})
