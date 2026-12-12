import { vi } from 'vitest'
import type { CocktailDetail, IngredientDetail } from '../api/types'

// Подмена API каталога для тестов: маленький набор данных и маршрутизация по пути.

const named = (slug: string, name: string) => ({ slug, name, is_fallback: false })

const rum = {
  ...named('white-rum', 'Белый ром'),
  is_alcoholic: true,
  is_basic: false,
  image_url: null,
}
const lime = { ...named('lime', 'Лайм'), is_alcoholic: false, is_basic: false, image_url: null }

export const MOJITO: CocktailDetail = {
  ...named('mojito', 'Мохито'),
  is_alcoholic: true,
  image_url: null,
  abv_estimate: 12,
  glass: named('highball', 'Хайбол'),
  method: named('muddle', 'Мадл'),
  difficulty: 2,
  popularity: 100,
  tags: [{ ...named('classic', 'Классика'), kind: 'style' }],
  description: 'Кубинская классика.',
  instructions: ['Подавить мяту.', 'Долить содовой.'],
  content_is_fallback: false,
  ingredients: [
    {
      ingredient: rum,
      amount: 45,
      unit: 'ml',
      amount_text: '1 1/2 oz',
      is_optional: false,
      substitutes: [],
    },
    {
      ingredient: lime,
      amount: 0.5,
      unit: 'piece',
      amount_text: null,
      is_optional: false,
      substitutes: [
        {
          ...named('lemon', 'Лимон'),
          is_alcoholic: false,
          is_basic: false,
          image_url: null,
          note: 'кислее',
        },
      ],
    },
    {
      ingredient: { ...lime, slug: 'soda', name: 'Содовая' },
      amount: null,
      unit: 'top',
      amount_text: null,
      is_optional: false,
      substitutes: [],
    },
    {
      ingredient: { ...lime, slug: 'mint', name: 'Мята' },
      amount: null,
      unit: null,
      amount_text: null,
      is_optional: true,
      substitutes: [],
    },
  ],
}

export const VIRGIN: CocktailDetail = {
  ...MOJITO,
  ...named('virgin-mojito', 'Безалкогольный мохито'),
  is_alcoholic: false,
  abv_estimate: 0,
  ingredients: MOJITO.ingredients.slice(1),
  content_is_fallback: true,
  instructions: ['Muddle mint.'],
}

const LIME_DETAIL: IngredientDetail = {
  ...lime,
  abv: null,
  category: named('garnish', 'Фрукты и зелень'),
  cocktail_count: 30,
  description: 'Цитрус.',
  content_is_fallback: false,
  substitutes: [],
  cocktails: [VIRGIN],
}

interface Options {
  total?: number
  nonAlcoholic?: number
}

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

export function mockCatalogApi({ total = 444, nonAlcoholic = 44 }: Options = {}) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), 'http://localhost')
    const path = url.pathname.replace('/api/v1', '')
    const include = url.searchParams.get('include_alcoholic') === 'true'
    const alcoholicOnly = url.searchParams.get('alcoholic')
    const gate = () => json({ detail: 'Age confirmation required', age_gate: true }, 451)

    if (path === '/cocktails') {
      let items = include ? [MOJITO, VIRGIN] : [VIRGIN]
      if (alcoholicOnly === 'true') items = items.filter((c) => c.is_alcoholic)
      if (alcoholicOnly === 'false') items = items.filter((c) => !c.is_alcoholic)
      const count =
        alcoholicOnly === 'false' || !include
          ? nonAlcoholic
          : alcoholicOnly === 'true'
            ? total - nonAlcoholic
            : total
      const page = Number(url.searchParams.get('page') ?? 1)
      const found = items.length ? count : 0
      // Страница за последней — пусто, но total настоящий (как в API).
      return json({
        items: page > Math.ceil(found / 24) ? [] : items,
        total: found,
        page,
        page_size: 24,
      })
    }
    if (path === '/cocktails/random') return json(VIRGIN)
    if (path === '/cocktails/mojito') return include ? json(MOJITO) : gate()
    if (path === '/cocktails/virgin-mojito') return json(VIRGIN)
    if (path === '/ingredients/lime') return json(LIME_DETAIL)
    if (path === '/ingredients/white-rum')
      return include ? json({ ...LIME_DETAIL, ...rum }) : gate()
    if (path === '/ingredients') {
      const wanted = url.searchParams.getAll('slug')
      const page = Number(url.searchParams.get('page') ?? 1)
      const all = [LIME_DETAIL, ...(include ? [{ ...LIME_DETAIL, ...rum }] : [])]
      const items = wanted.length ? all.filter((i) => wanted.includes(i.slug)) : all
      return json({ items: page > 1 ? [] : items, total: items.length, page, page_size: 48 })
    }
    if (path === '/match' && init?.method === 'POST') {
      // Бар с лаймом — «Безалкогольный мохито» готов; с белым ромом (и 18+) —
      // «Мохито», не хватает мяты.
      const body = JSON.parse(String(init.body)) as { ingredients: string[]; missing?: number }
      const results = [
        ...(body.ingredients.includes('lime')
          ? [{ cocktail: VIRGIN, missing: [], substitutions: [], matched: 2, required: 2 }]
          : []),
        ...(include && body.ingredients.includes('white-rum')
          ? [
              {
                cocktail: MOJITO,
                missing: [MOJITO.ingredients[3].ingredient],
                substitutions: [],
                matched: 2,
                required: 3,
              },
            ]
          : []),
      ]
      const counts = [0, 1, 2].map((n) => results.filter((r) => r.missing.length === n).length)
      const items =
        body.missing === undefined
          ? results
          : results.filter((r) => r.missing.length === body.missing)
      const page = Number(url.searchParams.get('page') ?? 1)
      return json({
        items: page > 1 ? [] : items,
        total: items.length,
        page,
        page_size: 12,
        counts,
      })
    }
    if (path === '/search') {
      const q = (url.searchParams.get('q') ?? '').toLowerCase()
      const cocktails = (include ? [MOJITO, VIRGIN] : [VIRGIN]).filter((c) =>
        c.name.toLowerCase().includes(q),
      )
      return json({
        cocktails,
        ingredients: [lime].filter((i) => i.name.toLowerCase().includes(q)),
      })
    }
    if (path === '/tags')
      return json([{ ...named('sour', 'Кислый'), kind: 'flavor' }, MOJITO.tags[0]])
    if (path === '/glasses')
      return json([
        { ...named('highball', 'Хайбол'), cocktail_count: 2 },
        { ...named('tiki', 'Тики'), cocktail_count: 0 },
      ])
    if (path === '/methods') return json([{ ...named('shake', 'Шейк'), cocktail_count: 5 }])
    if (path === '/ingredient-categories')
      return json([{ ...named('garnish', 'Фрукты и зелень'), sort_order: 70 }])
    return json({ detail: 'Not Found' }, 404)
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

/** Параметры последнего запроса к пути (для проверок «что ушло в API»). */
export function lastCall(
  fetchMock: ReturnType<typeof mockCatalogApi>,
  path: string,
): URLSearchParams | null {
  const calls = fetchMock.mock.calls.map(([input]) => new URL(String(input), 'http://localhost'))
  const match = calls.filter((url) => url.pathname === `/api/v1${path}`).pop()
  return match ? match.searchParams : null
}
