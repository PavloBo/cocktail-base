import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { STORAGE_KEYS } from '../lib/storage'
import { USER } from '../test/mockApi'
import { lastCall, mockCatalogApi, renderApp } from '../test/render'

afterEach(() => vi.unstubAllGlobals())

describe('каталог коктейлей', () => {
  it('показывает карточки и фильтры из API', async () => {
    mockCatalogApi()
    renderApp('/ru/cocktails')
    expect(await screen.findByRole('link', { name: 'Безалкогольный мохито' })).toHaveAttribute(
      'href',
      '/ru/cocktails/virgin-mojito',
    )
    expect(screen.getByText('Найдено 44 коктейля')).toBeInTheDocument()
    expect(await screen.findByRole('checkbox', { name: 'Кислый' })).toBeInTheDocument()
    expect(screen.getByRole('checkbox', { name: 'Хайбол' })).toBeInTheDocument()
    expect(screen.queryByRole('checkbox', { name: 'Тики' })).not.toBeInTheDocument() // 0 коктейлей
  })

  it('справочники админ получает мимо HTTP-кеша, остальные — из кеша', async () => {
    const tagsCache = (fetchMock: ReturnType<typeof mockCatalogApi>) =>
      fetchMock.mock.calls
        .filter(([input]) => String(input).includes('/api/v1/tags'))
        .map(([, init]) => (init as RequestInit | undefined)?.cache)
    const guest = mockCatalogApi()
    const { unmount } = renderApp('/ru/cocktails')
    await screen.findByRole('checkbox', { name: 'Кислый' })
    expect(tagsCache(guest)).toEqual([undefined])
    unmount()
    vi.unstubAllGlobals()

    const admin = mockCatalogApi({ user: { ...USER, role: 'admin' } })
    renderApp('/ru/cocktails')
    await screen.findByRole('checkbox', { name: 'Кислый' })
    await waitFor(() => expect(tagsCache(admin)).toContain('no-cache'))
  })

  it('фильтр попадает в URL и в запрос API, страница сбрасывается', async () => {
    const user = userEvent.setup()
    const fetchMock = mockCatalogApi()
    const { router } = renderApp('/ru/cocktails?page=3')
    await user.click(await screen.findByRole('checkbox', { name: 'Кислый' }))
    expect(router.state.location.search).toBe('?tag=sour')
    await waitFor(() => expect(lastCall(fetchMock, '/cocktails')?.getAll('tag')).toEqual(['sour']))
    expect(lastCall(fetchMock, '/cocktails')?.get('page')).toBe('1')

    await user.click(screen.getByRole('radio', { name: 'Безалкогольные' }))
    expect(router.state.location.search).toBe('?alcoholic=0&tag=sour')
    await user.click(screen.getByRole('button', { name: 'Сбросить фильтры' }))
    expect(router.state.location.search).toBe('')
  })

  it('«Алкогольные» без подтверждения возраста — модалка и заглушка', async () => {
    const user = userEvent.setup()
    const fetchMock = mockCatalogApi()
    renderApp('/ru/cocktails')
    await user.click(await screen.findByRole('radio', { name: 'Алкогольные' }))
    expect(screen.getByRole('dialog', { name: 'Вам есть 18 лет?' })).toBeInTheDocument()
    expect(screen.getByText('Алкогольный контент скрыт')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Мохито' })).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Да, мне есть 18' }))
    expect(await screen.findByRole('link', { name: 'Мохито' })).toBeInTheDocument()
    const params = lastCall(fetchMock, '/cocktails')
    expect(params?.get('alcoholic')).toBe('true')
    expect(params?.get('include_alcoholic')).toBe('true')
  })

  it('поиск на странице: с задержкой, в URL, сортировка «по совпадению»', async () => {
    const user = userEvent.setup()
    const fetchMock = mockCatalogApi()
    const { router } = renderApp('/ru/cocktails')
    await user.type(await screen.findByRole('searchbox', { name: 'Название' }), 'мохито')
    await waitFor(() =>
      expect(router.state.location.search).toBe('?q=%D0%BC%D0%BE%D1%85%D0%B8%D1%82%D0%BE'),
    )
    await waitFor(() => expect(lastCall(fetchMock, '/cocktails')?.get('sort')).toBe('relevance'))
    expect(screen.getByRole('combobox', { name: 'Сортировка' })).toHaveValue('relevance')
  })

  it('страница за последней — сообщение и переход на первую', async () => {
    const user = userEvent.setup()
    mockCatalogApi()
    const { router } = renderApp('/ru/cocktails?tag=sour&page=99')
    await user.click(await screen.findByRole('button', { name: 'На первую страницу' }))
    expect(router.state.location.search).toBe('?tag=sour')
    expect(await screen.findByRole('link', { name: 'Безалкогольный мохито' })).toBeInTheDocument()
  })

  it('«Алкогольные» без 18+ не запрашивают каталог зря', async () => {
    const fetchMock = mockCatalogApi()
    renderApp('/ru/cocktails?alcoholic=1')
    expect(await screen.findByText('Алкогольный контент скрыт')).toBeInTheDocument()
    expect(lastCall(fetchMock, '/cocktails')).toBeNull()
  })

  it('«Сбросить» при набранном, но не отправленном запросе очищает и поле', async () => {
    const user = userEvent.setup()
    mockCatalogApi()
    const { router } = renderApp('/ru/cocktails?tag=sour')
    const input = await screen.findByRole('searchbox', { name: 'Название' })
    await user.type(input, 'мох')
    await user.click(screen.getByRole('button', { name: 'Сбросить фильтры' }))
    expect(input).toHaveValue('')
    await new Promise((resolve) => setTimeout(resolve, 400))
    expect(router.state.location.search).toBe('')
  })

  it('фильтр во время задержки поиска сохраняет и запрос, и фильтр', async () => {
    const user = userEvent.setup()
    mockCatalogApi()
    const { router } = renderApp('/ru/cocktails')
    await user.type(await screen.findByRole('searchbox', { name: 'Название' }), 'мохито')
    await user.click(await screen.findByRole('checkbox', { name: 'Кислый' }))
    await new Promise((resolve) => setTimeout(resolve, 400))
    expect(Object.fromEntries(new URLSearchParams(router.state.location.search))).toEqual({
      q: 'мохито',
      tag: 'sour',
    })
  })

  it('фильтр по ингредиенту — чип с названием, который можно убрать', async () => {
    const user = userEvent.setup()
    mockCatalogApi()
    const { router } = renderApp('/ru/cocktails?ingredient=lime')
    await user.click(await screen.findByRole('button', { name: 'Убрать фильтр «Лайм»' }))
    expect(router.state.location.search).toBe('')
  })
})

describe('карточка коктейля', () => {
  it('алкогольный без подтверждения: 451 → гейт, после «Да» — рецепт', async () => {
    const user = userEvent.setup()
    mockCatalogApi()
    renderApp('/ru/cocktails/mojito')
    expect(await screen.findByRole('dialog')).toBeInTheDocument()
    expect(screen.getByText('Алкогольный контент скрыт')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Да, мне есть 18' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Мохито' })).toBeInTheDocument()
  })

  it('рецепт, порции и унции', async () => {
    const user = userEvent.setup()
    localStorage.setItem(STORAGE_KEYS.ageGate, 'confirmed')
    mockCatalogApi()
    renderApp('/ru/cocktails/mojito')
    const list = within(
      (await screen.findByRole('heading', { name: 'Ингредиенты' })).closest('section')!,
    )
    const row = (name: string) => list.getByRole('link', { name }).closest('li')!
    expect(row('Белый ром')).toHaveTextContent('45 мл')
    expect(row('Лайм')).toHaveTextContent('½ шт.')
    expect(row('Содовая')).toHaveTextContent('долить')
    expect(row('Мята')).toHaveTextContent('по желанию')
    expect(row('Мята')).toHaveTextContent('по вкусу')
    expect(row('Лайм')).toHaveTextContent('Можно заменить: Лимон — кислее')

    await user.click(list.getByRole('button', { name: 'Больше порций' }))
    expect(row('Белый ром')).toHaveTextContent('90 мл')
    expect(row('Лайм')).toHaveTextContent('1 шт.')

    await user.click(list.getByRole('radio', { name: 'oz' }))
    expect(row('Белый ром')).toHaveTextContent('3 oz')
    expect(localStorage.getItem(STORAGE_KEYS.units)).toBe('oz')
    expect(screen.getByText('Подавить мяту.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Классика' })).toHaveAttribute(
      'href',
      '/ru/cocktails?tag=classic',
    )
  })

  it('перевода нет — пометка', async () => {
    mockCatalogApi()
    renderApp('/ru/cocktails/virgin-mojito')
    expect(
      await screen.findByText('Перевода пока нет — текст показан на английском.'),
    ).toBeInTheDocument()
  })

  it('порции не переносятся на другой коктейль', async () => {
    const user = userEvent.setup()
    localStorage.setItem(STORAGE_KEYS.ageGate, 'confirmed')
    mockCatalogApi()
    const { router } = renderApp('/ru/cocktails/mojito')
    await user.click(await screen.findByRole('button', { name: 'Больше порций' }))
    expect(screen.getByText('2', { selector: 'output' })).toBeInTheDocument()
    await act(() => router.navigate('/ru/cocktails/virgin-mojito'))
    await screen.findByRole('heading', { level: 1, name: 'Безалкогольный мохито' })
    expect(screen.getByText('1', { selector: 'output' })).toBeInTheDocument()
  })

  it('несуществующий — 404', async () => {
    mockCatalogApi()
    renderApp('/ru/cocktails/nope')
    expect(await screen.findByRole('heading', { name: 'Страница не найдена' })).toBeInTheDocument()
  })
})

describe('карточка ингредиента', () => {
  it('коктейли с ним и ссылка на полный список', async () => {
    mockCatalogApi()
    renderApp('/ru/ingredients/lime')
    expect(await screen.findByRole('heading', { level: 1, name: 'Лайм' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Все коктейли (30)' })).toHaveAttribute(
      'href',
      '/ru/cocktails?ingredient=lime',
    )
    expect(screen.getByRole('link', { name: 'Фрукты и зелень' })).toHaveAttribute(
      'href',
      '/ru/ingredients?category=garnish',
    )
  })
})

describe('поиск с подсказками', () => {
  it('стрелка и Enter открывают подсказку', async () => {
    const user = userEvent.setup()
    mockCatalogApi()
    const { router } = renderApp('/ru/about')
    const input = screen.getAllByRole('combobox', { name: 'Поиск коктейлей' })[0]
    await user.type(input, 'мохито')
    const option = await screen.findByRole('option', { name: 'Безалкогольный мохито' })
    expect(input).toHaveAttribute('aria-expanded', 'true')
    await user.keyboard('{ArrowDown}')
    expect(input).toHaveAttribute('aria-activedescendant', option.id)
    await user.keyboard('{Enter}')
    expect(router.state.location.pathname).toBe('/ru/cocktails/virgin-mojito')
    expect(input).toHaveValue('')
  })

  it('Esc закрывает подсказки', async () => {
    const user = userEvent.setup()
    mockCatalogApi()
    renderApp('/ru/about')
    const input = screen.getAllByRole('combobox', { name: 'Поиск коктейлей' })[0]
    await user.type(input, 'лайм')
    expect(await screen.findByRole('option', { name: 'Лайм' })).toBeInTheDocument()
    await user.keyboard('{Escape}')
    expect(input).toHaveAttribute('aria-expanded', 'false')
  })
})

describe('главная', () => {
  it('без 18+ — «Популярные» и «Новые», с 18+ — «Безалкогольные»', async () => {
    const fetchMock = mockCatalogApi()
    renderApp('/ru')
    expect(await screen.findByRole('region', { name: 'Новые' })).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Безалкогольные' })).not.toBeInTheDocument()
    const requests = fetchMock.mock.calls.map(([input]) => new URL(String(input), 'http://x'))
    expect(requests.some((url) => url.searchParams.get('alcoholic') === 'false')).toBe(false)
  })

  it('подборки и случайный коктейль', async () => {
    const user = userEvent.setup()
    localStorage.setItem(STORAGE_KEYS.ageGate, 'confirmed')
    mockCatalogApi()
    const { router } = renderApp('/ru')
    expect(await screen.findByRole('region', { name: 'Безалкогольные' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Случайный коктейль' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/ru/cocktails/virgin-mojito'))
  })
})

describe('каталог ингредиентов', () => {
  it('категории и страница за последней', async () => {
    const user = userEvent.setup()
    mockCatalogApi()
    const { router } = renderApp('/ru/ingredients?page=5')
    await user.click(await screen.findByRole('button', { name: 'На первую страницу' }))
    expect(router.state.location.search).toBe('')
    expect(await screen.findByRole('link', { name: 'Лайм' })).toHaveAttribute(
      'href',
      '/ru/ingredients/lime',
    )
    await user.click(screen.getByRole('button', { name: 'Фрукты и зелень' }))
    expect(router.state.location.search).toBe('?category=garnish')
  })
})
