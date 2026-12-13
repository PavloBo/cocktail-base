import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { USER } from '../test/mockApi'
import { mockCatalogApi, renderApp } from '../test/render'

afterEach(() => {
  vi.unstubAllGlobals()
  localStorage.clear()
})

const ADMIN = { ...USER, role: 'admin' as const }

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

const states = { en: 'reviewed', ru: 'reviewed', uk: 'draft' }

/** Каталог из общего мока плюс маленькая админка в памяти. */
function mockAdminApi({ slugTaken = false } = {}) {
  const fetchMock = mockCatalogApi({ user: ADMIN })
  const base = fetchMock.getMockImplementation()!
  let importState = 'idle'
  const users = [
    {
      id: 1,
      email: ADMIN.email,
      display_name: 'Анна',
      role: 'admin',
      email_verified: true,
      created_at: '2026-12-01T00:00:00Z',
    },
    {
      id: 2,
      email: 'bob@example.com',
      display_name: null,
      role: 'user',
      email_verified: false,
      created_at: '2026-12-02T00:00:00Z',
    },
  ]
  fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), 'http://localhost')
    const path = url.pathname.replace('/api/v1', '')
    const method = init?.method ?? 'GET'
    if (!path.startsWith('/admin')) return base(input, init)
    if (path === '/admin/cocktails' && method === 'GET')
      return json({
        items: [
          {
            id: 7,
            slug: 'mojito',
            name: 'Мохито',
            external_id: '11000',
            is_alcoholic: true,
            translations: states,
          },
        ],
        total: 1,
        page: 1,
        page_size: 50,
      })
    if (path === '/admin/cocktails' && method === 'POST') {
      if (slugTaken) return json({ detail: 'slug_taken' }, 409)
      const body = JSON.parse(String(init?.body))
      return json(
        {
          ...body,
          id: 42,
          external_id: null,
          is_alcoholic: false,
          ingredients: [],
          updated_at: 'now',
        },
        201,
      )
    }
    if (path === '/admin/cocktails/42')
      return json({
        id: 42,
        slug: 'sunrise',
        external_id: null,
        is_alcoholic: false,
        translations: {
          en: { name: 'Sunrise', description: null, instructions: ['Build.'], is_reviewed: true },
        },
        glass: null,
        method: null,
        difficulty: null,
        abv_estimate: null,
        popularity: 0,
        image_url: null,
        is_alcoholic_override: null,
        tags: [],
        ingredients: [
          {
            ingredient: 'lime',
            ingredient_name: 'Lime',
            amount: 20,
            unit: 'ml',
            amount_text: null,
            is_optional: false,
          },
        ],
        updated_at: 'now',
      })
    if (path === '/admin/ingredients')
      return json({
        items: [
          {
            id: 3,
            slug: 'lime',
            name: 'Лайм',
            external_id: null,
            is_alcoholic: false,
            translations: states,
          },
        ],
        total: 1,
        page: 1,
        page_size: 20,
      })
    if (path === '/admin/tags')
      return json([
        {
          id: 1,
          slug: 'classic',
          kind: 'style',
          translations: { en: 'Classic', ru: 'Классика' },
          cocktail_count: 1,
        },
      ])
    if (path === '/admin/import' && method === 'POST') {
      importState = 'running'
      return json(
        { state: 'running', started_at: '2026-12-13T10:00:00Z', finished_at: null, summary: null },
        202,
      )
    }
    if (path === '/admin/import')
      return json({ state: importState, started_at: null, finished_at: null, summary: null })
    if (path === '/admin/users') return json({ items: users, total: 2, page: 1, page_size: 50 })
    if (path === '/admin/analytics') {
      const empty: never[] = []
      return json({
        date_from: url.searchParams.get('from'),
        date_to: url.searchParams.get('to'),
        visitors: 12,
        pageviews: 30,
        pages_per_visitor: 2.5,
        days: [
          { day: '2026-12-09', visitors: 5, pageviews: 10 },
          { day: '2026-12-10', visitors: 7, pageviews: 20 },
        ],
        pages: [{ value: '/cocktails/mojito', count: 9 }],
        cocktails: [{ value: 'mojito', count: 9 }],
        ingredients: empty,
        searches: [{ value: 'мохито', count: 4 }],
        empty_searches: [{ value: 'негрони', count: 2 }],
        filters: [{ value: 'strength', count: 3 }],
        bar_ingredients: empty,
        matches: 6,
        empty_matches: 1,
        referrers: empty,
        utm_sources: empty,
        utm_mediums: empty,
        utm_campaigns: empty,
        locales: empty,
        devices: [
          { value: 'mobile', count: 8 },
          { value: 'desktop', count: 4 },
        ],
        browsers: empty,
        systems: empty,
        countries: empty,
        age_gate: [
          { value: 'shown', count: 5 },
          { value: 'confirmed', count: 4 },
        ],
        signups: empty,
        logins: [{ value: 'google', count: 1 }],
      })
    }
    if (path === '/admin/users/2/role') {
      users[1].role = JSON.parse(String(init?.body)).role
      return json(users[1])
    }
    return json({ detail: 'Not Found' }, 404)
  })
  return fetchMock
}

const calls = (fetchMock: ReturnType<typeof mockCatalogApi>, path: string, method: string) =>
  fetchMock.mock.calls.filter(
    ([input, init]) =>
      new URL(String(input), 'http://localhost').pathname === `/api/v1${path}` &&
      (init?.method ?? 'GET') === method,
  )

describe('админка', () => {
  it('гостю — 404 и никаких ссылок на неё', async () => {
    mockCatalogApi()
    renderApp('/ru/admin')
    expect(await screen.findByRole('heading', { name: 'Страница не найдена' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Админка' })).not.toBeInTheDocument()
  })

  it('обычному пользователю — тоже 404, запросов к админке нет', async () => {
    const fetchMock = mockCatalogApi({ user: USER })
    renderApp('/ru/admin/cocktails')
    expect(await screen.findByRole('heading', { name: 'Страница не найдена' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Админка' })).not.toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([input]) => String(input).includes('/admin'))).toBe(false)
  })

  it('администратору — ссылка в меню и список коктейлей с состоянием переводов', async () => {
    const fetchMock = mockAdminApi()
    const { router } = renderApp('/ru/admin')
    expect(await screen.findByRole('link', { name: 'Мохито' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/ru/admin/cocktails')
    expect(screen.getByRole('link', { name: 'Админка' })).toBeInTheDocument()
    expect(screen.getByText('uk')).toHaveAttribute('title', 'черновик, не проверен')
    // Запросы админки — с X-Viewer: при истёкшем токене клиент обновит сессию.
    const [, init] = calls(fetchMock, '/admin/cocktails', 'GET')[0]
    expect(new Headers(init?.headers).get('X-Viewer')).toBe('1')
  })

  it('новый коктейль на трёх языках уходит одним запросом', async () => {
    const user = userEvent.setup()
    const fetchMock = mockAdminApi()
    const { router } = renderApp('/ru/admin/cocktails/new')
    await user.type(await screen.findByLabelText('slug'), 'sunrise')
    const english = screen.getByRole('group', { name: /English/ })
    await user.type(within(english).getByLabelText('Название'), 'Sunrise')
    await user.type(
      within(english).getByLabelText('Шаги — по одному в строке'),
      'Build.{Enter}Stir.',
    )
    const russian = screen.getByRole('group', { name: 'Русский' })
    await user.type(within(russian).getByLabelText('Название'), 'Рассвет')
    const ukrainian = screen.getByRole('group', { name: 'Українська' })
    await user.type(within(ukrainian).getByLabelText('Название'), 'Світанок')
    await user.click(within(ukrainian).getByLabelText('Перевод проверен'))
    await user.type(screen.getByLabelText('Ингредиент 1'), 'lime')
    await user.type(screen.getByLabelText('Количество'), '20')
    await user.click(screen.getByRole('checkbox', { name: 'Классика' }))
    await user.click(screen.getByRole('button', { name: 'Сохранить' }))

    await waitFor(() => expect(router.state.location.pathname).toBe('/ru/admin/cocktails/42'))
    const [, init] = calls(fetchMock, '/admin/cocktails', 'POST')[0]
    expect(JSON.parse(String(init?.body))).toEqual({
      slug: 'sunrise',
      translations: {
        en: {
          name: 'Sunrise',
          description: null,
          instructions: ['Build.', 'Stir.'],
          is_reviewed: true,
        },
        ru: { name: 'Рассвет', description: null, instructions: [], is_reviewed: true },
        uk: { name: 'Світанок', description: null, instructions: [], is_reviewed: false },
      },
      glass: null,
      method: null,
      difficulty: null,
      abv_estimate: null,
      popularity: 0,
      image_url: null,
      is_alcoholic_override: null,
      tags: ['classic'],
      ingredients: [
        { ingredient: 'lime', amount: 20, unit: 'ml', amount_text: null, is_optional: false },
      ],
    })
    expect(await screen.findByRole('heading', { name: 'Sunrise' })).toBeInTheDocument()
  })

  it('ошибка сервера показывается словами', async () => {
    const user = userEvent.setup()
    mockAdminApi({ slugTaken: true })
    renderApp('/ru/admin/cocktails/new')
    await user.type(await screen.findByLabelText('slug'), 'mojito')
    const english = screen.getByRole('group', { name: /English/ })
    await user.type(within(english).getByLabelText('Название'), 'Mojito')
    await user.click(screen.getByRole('button', { name: 'Сохранить' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Такой slug уже занят.')
  })

  it('неразборчивое число и перевод без названия не уходят на сервер', async () => {
    const user = userEvent.setup()
    const fetchMock = mockAdminApi()
    renderApp('/ru/admin/cocktails/new')
    await user.type(await screen.findByLabelText('slug'), 'sunrise')
    const english = screen.getByRole('group', { name: /English/ })
    await user.type(within(english).getByLabelText('Название'), 'Sunrise')
    const russian = screen.getByRole('group', { name: 'Русский' })
    await user.type(within(russian).getByLabelText('Описание'), 'Описание без названия')
    await user.type(screen.getByLabelText('Количество'), '2 oz')
    await user.click(screen.getByRole('button', { name: 'Сохранить' }))
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Название (Русский)')
    expect(alert).toHaveTextContent('Количество 1')
    expect(calls(fetchMock, '/admin/cocktails', 'POST')).toHaveLength(0)
  })

  it('уход с несохранённой формы спрашивает подтверждение', async () => {
    const user = userEvent.setup()
    mockAdminApi()
    const { router } = renderApp('/ru/admin/cocktails/new')
    await user.type(await screen.findByLabelText('slug'), 'draft')
    await user.click(screen.getByRole('link', { name: 'Теги' }))
    expect(await screen.findByText('Остаться')).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/ru/admin/cocktails/new')
    await user.click(screen.getByRole('button', { name: 'Уйти без сохранения' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/ru/admin/tags'))
  })

  it('не-админу заголовок вкладки — от 404', async () => {
    mockCatalogApi({ user: USER })
    renderApp('/ru/admin')
    await screen.findByRole('heading', { name: 'Страница не найдена' })
    expect(document.title).not.toContain('Админка')
  })

  it('импорт запускается и показывает состояние', async () => {
    const user = userEvent.setup()
    const fetchMock = mockAdminApi()
    renderApp('/ru/admin/import')
    expect(await screen.findByText('Импорт ещё не запускали.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Запустить импорт' }))
    expect(await screen.findByText('Импорт идёт…')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Запустить импорт' })).toBeDisabled()
    expect(calls(fetchMock, '/admin/import', 'POST')).toHaveLength(1)
  })

  it('роль меняется у других, свою — нельзя', async () => {
    const user = userEvent.setup()
    const fetchMock = mockAdminApi()
    renderApp('/ru/admin/users')
    await user.click(
      await screen.findByRole('button', { name: 'Сделать администратором: bob@example.com' }),
    )
    // Своей строки с кнопкой нет, а смена — только после «Да».
    expect(screen.queryByRole('button', { name: new RegExp(ADMIN.email) })).not.toBeInTheDocument()
    expect(screen.getByText('Сделать bob@example.com администратором?')).toBeInTheDocument()
    expect(calls(fetchMock, '/admin/users/2/role', 'PUT')).toHaveLength(0)
    await user.click(screen.getByRole('button', { name: 'Да' }))
    await waitFor(() => expect(calls(fetchMock, '/admin/users/2/role', 'PUT')).toHaveLength(1))
    const [, init] = calls(fetchMock, '/admin/users/2/role', 'PUT')[0]
    expect(JSON.parse(String(init?.body))).toEqual({ role: 'admin' })
  })

  it('статистика: сводка, топы словами, период и экспорт', async () => {
    const user = userEvent.setup()
    const fetchMock = mockAdminApi()
    renderApp('/ru/admin/analytics')
    expect(await screen.findByRole('heading', { name: 'Статистика' })).toBeInTheDocument()
    expect(await screen.findByText('Поиск без результатов')).toBeInTheDocument()
    expect(screen.getByText('негрони')).toBeInTheDocument()
    expect(screen.getByText('телефон')).toBeInTheDocument() // mobile — словами
    expect(screen.getByText('крепость')).toBeInTheDocument()
    expect(screen.getByText('подтверждён')).toBeInTheDocument()
    expect(screen.getByText('2,5')).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'Посетители по дням' })).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: '7 дней' }))
    await waitFor(() => {
      const last = calls(fetchMock, '/admin/analytics', 'GET').at(-1)!
      const url = new URL(String(last[0]), 'http://localhost')
      const from = new Date(`${url.searchParams.get('from')}T00:00:00Z`)
      const to = new Date(`${url.searchParams.get('to')}T00:00:00Z`)
      expect((to.getTime() - from.getTime()) / 86_400_000).toBe(6)
    })
    expect(screen.getByRole('link', { name: 'Скачать CSV' }).getAttribute('href')).toMatch(
      /^\/api\/v1\/admin\/analytics\/export\.csv\?from=\d{4}-\d{2}-\d{2}&to=/,
    )

    await user.click(screen.getByRole('button', { name: 'Свой период' }))
    const from = screen.getByLabelText('С')
    await user.clear(from)
    await user.type(from, '2030-01-01')
    expect(await screen.findByText('Начало периода позже конца.')).toBeInTheDocument()
  })
})
