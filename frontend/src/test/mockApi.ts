import { vi } from 'vitest'
import type { CocktailDetail, IngredientDetail, IngredientRef } from '../api/types'
import type { OwnIngredient, Recipe, RecipeInput } from '../recipes/api'
import type { Profile } from '../auth/session'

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
  /** Кто уже вошёл (null — гость). */
  user?: Profile | null
  /** Настроен ли вход через Google. */
  google?: boolean
  /** Бар вошедшего на сервере. */
  serverBar?: string[]
  /** Сколько ингредиентов помещается в серверный бар. */
  barLimit?: number
  /** Сколько позиций помещается в список покупок. */
  shoppingLimit?: number
}

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

export const USER: Profile = {
  id: 1,
  email: 'anna@example.com',
  display_name: 'Анна',
  role: 'user',
  locale: 'ru',
  theme: 'auto',
  units: 'ml',
  email_verified: true,
  age_confirmed: false,
  has_password: true,
  providers: [],
  created_at: '2026-12-01T00:00:00Z',
}
export const PASSWORD = 'correct horse battery'

export function mockCatalogApi({
  total = 444,
  nonAlcoholic = 44,
  user = null,
  google = false,
  serverBar = [],
  barLimit = 100,
  shoppingLimit = 200,
}: Options = {}) {
  // Сервер входа в памяти: кто вошёл и что прислали.
  let current: Profile | null = user
  // Личные данные вошедшего: бар, избранное, оценки, список покупок.
  const store = {
    bar: [...serverBar],
    favorites: new Set<string>(),
    ratings: new Map<string, { rating: number | null; note: string | null }>(),
    shopping: new Map<string, string[]>(),
    recipes: new Map<number, Recipe>(),
    ownIngredients: [] as OwnIngredient[],
  }
  let nextId = 1
  const slugOf = (name: string) =>
    `${
      name
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, '-')
        .replace(/^-|-$/g, '') || 'item'
    }--u1`
  const knownIngredients = (): IngredientRef[] => [lime, rum, ...store.ownIngredients]
  const recipeDetail = (recipe: Recipe): CocktailDetail => ({
    ...named(recipe.slug, recipe.name),
    is_alcoholic: recipe.is_alcoholic,
    image_url: null,
    is_private: true,
    abv_estimate: null,
    glass: recipe.glass ? named(recipe.glass, recipe.glass) : null,
    method: recipe.method ? named(recipe.method, recipe.method) : null,
    difficulty: recipe.difficulty,
    popularity: 0,
    tags: [],
    description: recipe.description,
    instructions: recipe.instructions,
    content_is_fallback: false,
    recipe_id: recipe.id,
    ingredients: recipe.ingredients.map((line) => ({
      ...line,
      amount_text: null,
      substitutes: [],
    })),
  })
  // Свои рецепты и ингредиенты (этап 9).
  const recipesApi = (
    path: string,
    method: string,
    body: Record<string, unknown>,
    include: boolean,
  ) => {
    if (path === '/me/recipes' && method === 'GET') {
      const items = [...store.recipes.values()].reverse().map((recipe) => ({
        ...recipeDetail(recipe),
        id: recipe.id,
      }))
      return json({ items, hidden_alcoholic: 0 })
    }
    const save = (id: number, input: RecipeInput, slug: string) => {
      const refs = knownIngredients()
      const lines = input.ingredients.map((line) => ({
        ...line,
        ingredient: refs.find((ref) => ref.slug === line.ingredient)!,
      }))
      if (lines.some((line) => !line.ingredient))
        return json({ detail: { code: 'unknown_ingredient', values: [] } }, 422)
      const recipe: Recipe = {
        ...input,
        id,
        slug,
        is_alcoholic: lines.some((line) => line.ingredient.is_alcoholic),
        ingredients: lines,
      }
      store.recipes.set(id, recipe)
      return json(recipe, id === nextId - 1 ? 201 : 200)
    }
    if (path === '/me/recipes' && method === 'POST') {
      const id = nextId++
      return save(id, body as unknown as RecipeInput, slugOf(String(body.name)))
    }
    const one = path.match(/^\/me\/recipes\/(\d+)$/)
    if (one) {
      const recipe = store.recipes.get(Number(one[1]))
      if (!recipe) return json({ detail: 'not_found' }, 404)
      if (method === 'GET') return json(recipe)
      if (method === 'PUT') return save(recipe.id, body as unknown as RecipeInput, recipe.slug)
      if (method === 'DELETE') {
        store.recipes.delete(recipe.id)
        return new Response(null, { status: 204 })
      }
    }
    if (path === '/me/ingredients' && method === 'GET')
      return json(
        store.ownIngredients.map((item) => ({
          ...item,
          recipe_count: [...store.recipes.values()].filter((recipe) =>
            recipe.ingredients.some((line) => line.ingredient.slug === item.slug),
          ).length,
        })),
      )
    if (path === '/me/ingredients' && method === 'POST') {
      if (body.is_alcoholic && !include)
        return json({ detail: 'Age confirmation required', age_gate: true }, 451)
      const ingredient: OwnIngredient = {
        ...named(slugOf(String(body.name)), String(body.name)),
        id: nextId++,
        locale: body.locale as OwnIngredient['locale'],
        is_alcoholic: Boolean(body.is_alcoholic),
        is_basic: false,
        image_url: null,
        is_private: true,
        abv: (body.abv as number | null) ?? null,
        category: null,
        recipe_count: 0,
      }
      store.ownIngredients.push(ingredient)
      return json(ingredient, 201)
    }
    const ownIngredient = path.match(/^\/me\/ingredients\/(\d+)$/)
    if (ownIngredient && method === 'PUT') {
      const id = Number(ownIngredient[1])
      const target = store.ownIngredients.find((item) => item.id === id)
      if (!target) return json({ detail: 'not_found' }, 404)
      Object.assign(target, {
        name: String(body.name),
        is_alcoholic: Boolean(body.is_alcoholic),
        abv: (body.abv as number | null) ?? null,
      })
      return json(target)
    }
    if (ownIngredient && method === 'DELETE') {
      const id = Number(ownIngredient[1])
      const target = store.ownIngredients.find((item) => item.id === id)
      if (!target) return json({ detail: 'not_found' }, 404)
      const used = [...store.recipes.values()].some((recipe) =>
        recipe.ingredients.some((line) => line.ingredient.slug === target.slug),
      )
      if (used) return json({ detail: 'ingredient_in_use' }, 409)
      store.ownIngredients = store.ownIngredients.filter((item) => item.id !== id)
      return new Response(null, { status: 204 })
    }
    return undefined
  }
  const personalApi = (
    path: string,
    method: string,
    body: Record<string, unknown>,
  ): Response | undefined => {
    const bar = store.bar
    const respondBar = () => json({ ingredients: bar })
    if (path === '/me/bar' && method === 'GET') return respondBar()
    if (path === '/me/bar' && method === 'PUT') {
      store.bar = [...(body.ingredients as string[])]
      return json({ ingredients: store.bar })
    }
    if (path === '/me/bar/merge') {
      for (const slug of body.ingredients as string[]) if (!bar.includes(slug)) bar.push(slug)
      return respondBar()
    }
    const barItem = /^\/me\/bar\/([a-z0-9-]+)$/.exec(path)
    if (barItem && method === 'PUT') {
      if (!bar.includes(barItem[1]) && bar.length >= barLimit)
        return json({ detail: 'bar_full' }, 409)
      if (!bar.includes(barItem[1])) bar.push(barItem[1])
      return respondBar()
    }
    if (barItem && method === 'DELETE') {
      store.bar = bar.filter((slug) => slug !== barItem[1])
      return json({ ingredients: store.bar })
    }
    const cocktails: Record<string, CocktailDetail> = { mojito: MOJITO, 'virgin-mojito': VIRGIN }
    if (path === '/me/favorites') {
      const items = [...store.favorites].reverse().map((slug) => cocktails[slug])
      return json({ items, total: items.length, page: 1, page_size: 24, hidden_alcoholic: 0 })
    }
    const favorite = /^\/me\/favorites\/([a-z0-9-]+)$/.exec(path)
    if (favorite) {
      if (!cocktails[favorite[1]]) return json({ detail: 'not_found' }, 404)
      if (method === 'PUT') store.favorites.add(favorite[1])
      else store.favorites.delete(favorite[1])
      return new Response(null, { status: 204 })
    }
    const personal = /^\/me\/cocktails\/([a-z0-9-]+)$/.exec(path)
    if (personal) {
      const slug = personal[1]
      const rating = store.ratings.get(slug)
      return json({
        favorite: store.favorites.has(slug),
        rating: rating?.rating ?? null,
        note: rating?.note ?? null,
        shopping: [...store.shopping].filter(([, list]) => list.includes(slug)).map(([i]) => i),
      })
    }
    const rating = /^\/me\/ratings\/([a-z0-9-]+)$/.exec(path)
    if (rating) {
      const note = typeof body.note === 'string' && body.note.trim() ? body.note.trim() : null
      const value = { rating: (body.rating as number | null) ?? null, note }
      store.ratings.set(rating[1], value)
      return json(value)
    }
    const shoppingList = () => {
      const all = [LIME_DETAIL, MOJITO.ingredients[3].ingredient, rum]
      return {
        items: [...store.shopping].map(([slug, list]) => ({
          ingredient: all.find((i) => i.slug === slug),
          category: named('garnish', 'Фрукты и зелень'),
          cocktails: list.map((c) => cocktails[c]),
        })),
        hidden_alcoholic: 0,
      }
    }
    if (path === '/me/shopping-list' && method === 'GET') return json(shoppingList())
    if (path === '/me/shopping-list' && method === 'DELETE') {
      store.shopping.clear()
      return new Response(null, { status: 204 })
    }
    if (path === '/me/shopping-list' && method === 'POST') {
      // Мохито: не хватает того, чего нет в баре, из рома, мяты и лайма.
      const added: string[] = []
      for (const cocktail of body.cocktails as string[]) {
        const needed = cocktail === 'mojito' ? ['white-rum', 'mint', 'lime'] : ['lime']
        for (const slug of needed.filter((i) => !bar.includes(i))) {
          if (!store.shopping.has(slug)) {
            if (store.shopping.size >= shoppingLimit)
              return json({ detail: 'shopping_list_full' }, 409)
            store.shopping.set(slug, [])
            added.push(slug)
          }
          const list = store.shopping.get(slug)!
          if (!list.includes(cocktail)) list.push(cocktail)
        }
      }
      return json({ ...shoppingList(), added })
    }
    const item = /^\/me\/shopping-list\/([a-z0-9-]+)(\/bought)?$/.exec(path)
    if (item) {
      if (!store.shopping.has(item[1])) return json({ detail: 'not_found' }, 404)
      if (item[2]) {
        if (bar.length >= barLimit) return json({ detail: 'bar_full' }, 409)
        if (!bar.includes(item[1])) bar.push(item[1])
      }
      store.shopping.delete(item[1])
      return new Response(null, { status: 204 })
    }
    return undefined
  }
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), 'http://localhost')
    const path = url.pathname.replace('/api/v1', '')
    const method = init?.method ?? 'GET'
    const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : {}
    const headers = (init?.headers ?? {}) as Record<string, string>

    if (path.startsWith('/auth') || path.startsWith('/me')) {
      if (method !== 'GET' && headers['X-CSRF-Token'] !== 'csrf') {
        return json({ detail: 'csrf_failed' }, 403)
      }
      if (path === '/auth/csrf') {
        document.cookie = 'csrf_token=csrf; path=/'
        return json({ csrf_token: 'csrf' })
      }
      if (path === '/auth/me') {
        document.cookie = 'csrf_token=csrf; path=/'
        return json({ user: current, can_refresh: false, csrf_token: 'csrf', google })
      }
      if (path === '/auth/login') {
        if (body.email === 'new@example.com' && body.password === PASSWORD)
          return json({ detail: 'email_not_verified' }, 403)
        if (body.email !== USER.email || body.password !== PASSWORD)
          return json({ detail: 'invalid_credentials' }, 401)
        current = { ...USER }
        return json(current)
      }
      if (['/auth/register', '/auth/resend-verification', '/auth/forgot-password'].includes(path))
        return json({ detail: 'accepted' }, 202)
      if (path === '/auth/verify-email' || path === '/auth/reset-password') {
        if (body.token === 'used-token') return json({ detail: 'already_verified' }, 400)
        if (body.token !== 'good-token') return json({ detail: 'invalid_token' }, 400)
        current = { ...USER }
        return json(current)
      }
      if (path === '/auth/logout') {
        current = null
        return new Response(null, { status: 204 })
      }
      if (!current) return json({ detail: 'not_authenticated' }, 401)
      if (path === '/me' && method === 'PATCH') {
        current = { ...current, ...body }
        return json(current)
      }
      if (path === '/me' && method === 'DELETE') {
        if (body.password !== PASSWORD) return json({ detail: 'confirmation_failed' }, 400)
        current = null
        return new Response(null, { status: 204 })
      }
      if (path === '/me/password') {
        if (current.has_password && body.current_password !== PASSWORD)
          return json({ detail: 'wrong_password' }, 400)
        current = { ...current, has_password: true }
        return json(current)
      }
      if (path === '/me/age-confirmation') {
        current = { ...current, age_confirmed: true }
        return json(current)
      }
      const personal =
        personalApi(path, method, body) ??
        recipesApi(path, method, body, url.searchParams.get('include_alcoholic') === 'true')
      if (personal) return personal
      if (path === '/me') return json(current)
    }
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
    // Как сервер: свои записи — только тому, кем клиент себя назвал (X-Viewer).
    const viewer = headers['X-Viewer']
    if (viewer !== undefined && viewer !== String(current?.id))
      return json({ detail: 'session_expired' }, 401)
    const isViewer = viewer !== undefined
    const ownRecipe = isViewer
      ? [...store.recipes.values()].find((recipe) => `/cocktails/${recipe.slug}` === path)
      : undefined
    if (ownRecipe) return json(recipeDetail(ownRecipe))
    if (path === '/cocktails/mojito') return include ? json(MOJITO) : gate()
    if (path === '/cocktails/virgin-mojito') return json(VIRGIN)
    if (path === '/ingredients/lime') return json(LIME_DETAIL)
    if (path === '/ingredients/white-rum')
      return include ? json({ ...LIME_DETAIL, ...rum }) : gate()
    if (path === '/ingredients') {
      const wanted = url.searchParams.getAll('slug')
      const page = Number(url.searchParams.get('page') ?? 1)
      const q = (url.searchParams.get('q') ?? '').toLowerCase()
      const own = isViewer
        ? store.ownIngredients.map((item) => ({ ...LIME_DETAIL, ...item, cocktail_count: 0 }))
        : []
      const all = [LIME_DETAIL, ...(include ? [{ ...LIME_DETAIL, ...rum }] : []), ...own]
      const found = q ? all.filter((i) => i.name.toLowerCase().includes(q)) : all
      const items = wanted.length ? found.filter((i) => wanted.includes(i.slug)) : found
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
