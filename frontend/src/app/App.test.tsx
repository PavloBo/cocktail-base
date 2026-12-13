import { act, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { STORAGE_KEYS } from '../lib/storage'
import { mockCatalogApi, renderApp } from '../test/render'

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('маршруты и язык', () => {
  it('«/» ведёт на язык браузера', async () => {
    mockCatalogApi()
    vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['uk-UA', 'en'])
    const { router } = renderApp('/')
    await waitFor(() => expect(router.state.location.pathname).toBe('/uk'))
    expect(await screen.findByRole('heading', { level: 1 })).toHaveTextContent('Коктейлі з того')
  })

  it('сохранённый выбор важнее языка браузера', async () => {
    mockCatalogApi()
    localStorage.setItem(STORAGE_KEYS.language, 'en')
    vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['uk-UA'])
    const { router } = renderApp('/')
    await waitFor(() => expect(router.state.location.pathname).toBe('/en'))
  })

  it('неподдерживаемый язык браузера → русский', async () => {
    mockCatalogApi()
    vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['de-DE', 'fr'])
    const { router } = renderApp('/')
    await waitFor(() => expect(router.state.location.pathname).toBe('/ru'))
  })

  it('переключатель языка сохраняет путь и запоминает выбор', async () => {
    const user = userEvent.setup()
    const { router } = renderApp('/ru/about')
    expect(screen.getByRole('heading', { level: 1, name: 'О сайте' })).toBeInTheDocument()

    await user.click(screen.getByRole('link', { name: 'EN English' }))
    expect(router.state.location.pathname).toBe('/en/about')
    expect(await screen.findByRole('heading', { level: 1, name: 'About' })).toBeInTheDocument()
    expect(document.documentElement.lang).toBe('en')
    expect(localStorage.getItem(STORAGE_KEYS.language)).toBe('en')
    expect(screen.getByRole('link', { name: 'EN English' })).toHaveAttribute('aria-current', 'true')
  })

  it('неизвестная страница — 404 внутри раскладки', () => {
    renderApp('/ru/nope')
    expect(screen.getByRole('heading', { name: 'Страница не найдена' })).toBeInTheDocument()
    expect(screen.getByRole('navigation', { name: 'Основная навигация' })).toBeInTheDocument()
  })

  it('неизвестный префикс языка — 404 на языке браузера', async () => {
    vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['en-US'])
    renderApp('/de/about')
    expect(await screen.findByRole('heading', { name: 'Page not found' })).toBeInTheDocument()
    expect(document.documentElement.lang).toBe('en')
  })

  it('путь без языка (в том числе «//host») — 404, а не ошибка', () => {
    vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['ru'])
    renderApp('//example.com/x')
    expect(screen.getByRole('heading', { name: 'Страница не найдена' })).toBeInTheDocument()
  })

  it('префикс языка в верхнем регистре исправляется', async () => {
    const { router } = renderApp('/RU/about?x=1#privacy')
    await waitFor(() => expect(router.state.location.pathname).toBe('/ru/about'))
    expect(router.state.location.search).toBe('?x=1')
    expect(router.state.location.hash).toBe('#privacy')
  })

  it('переключатель языка сохраняет якорь', () => {
    renderApp('/ru/about#privacy')
    expect(screen.getByRole('link', { name: 'UA Українська' })).toHaveAttribute(
      'href',
      '/uk/about#privacy',
    )
    expect(screen.getByRole('link', { name: 'UA Українська' })).toHaveTextContent('UA')
  })

  it('поиск из шапки ведёт в каталог с запросом', async () => {
    const user = userEvent.setup()
    mockCatalogApi()
    const { router } = renderApp('/ru/about')
    const input = screen.getAllByRole('combobox', { name: 'Поиск коктейлей' })[0]
    await user.type(input, 'мохито{Enter}')
    // Маршрут каталога ленивый — адрес меняется после загрузки чанка.
    await waitFor(() => expect(router.state.location.pathname).toBe('/ru/cocktails'))
    expect(router.state.location.search).toBe('?q=%D0%BC%D0%BE%D1%85%D0%B8%D1%82%D0%BE')
  })

  it('футер: дисклеймер и атрибуция', () => {
    renderApp('/ru/about')
    expect(screen.getByText(/вредит вашему здоровью/)).toBeInTheDocument()
    const links = screen.getAllByRole('link', { name: 'TheCocktailDB' })
    expect(links[0]).toHaveAttribute('href', 'https://www.thecocktaildb.com/')
    expect(links[0]).toHaveAttribute('rel', 'noopener noreferrer')
  })
})

describe('тема', () => {
  it('переключается по кругу и сохраняется', async () => {
    const user = userEvent.setup()
    renderApp('/ru/about')
    const button = () => screen.getByRole('button', { name: /^Тема:/ })
    expect(button()).toHaveAccessibleName('Тема: как в системе. Нажмите, чтобы сменить')
    expect(document.documentElement.dataset.theme).toBeUndefined()

    await user.click(button())
    expect(document.documentElement.dataset.theme).toBe('light')
    expect(localStorage.getItem(STORAGE_KEYS.theme)).toBe('light')

    await user.click(button())
    expect(document.documentElement.dataset.theme).toBe('dark')

    await user.click(button())
    expect(document.documentElement.dataset.theme).toBeUndefined()
    expect(localStorage.getItem(STORAGE_KEYS.theme)).toBeNull()
  })

  it('тема из другой вкладки применяется', () => {
    renderApp('/ru/about')
    act(() => {
      localStorage.setItem(STORAGE_KEYS.theme, 'dark')
      window.dispatchEvent(new StorageEvent('storage', { key: STORAGE_KEYS.theme }))
    })
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(screen.getByRole('button', { name: /^Тема: тёмная/ })).toBeInTheDocument()
  })

  it('сохранённая тема применяется при запуске', () => {
    localStorage.setItem(STORAGE_KEYS.theme, 'dark')
    renderApp('/ru/about')
    expect(screen.getByRole('button', { name: /^Тема: тёмная/ })).toBeInTheDocument()
  })
})

describe('главная и гейт 18+', () => {
  it('без подтверждения запрашивает только безалкогольное', async () => {
    const fetchMock = mockCatalogApi()
    renderApp('/ru')
    expect(await screen.findByText('В базе 44 коктейля')).toBeInTheDocument()
    const url = fetchMock.mock.calls
      .map(([input]) => new URL(String(input), 'http://localhost'))
      .find((call) => call.pathname === '/api/v1/cocktails')!
    expect(url.searchParams.get('include_alcoholic')).toBe('false')
    expect(url.searchParams.get('lang')).toBe('ru')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument() // главная сама не спрашивает
  })

  it('после подтверждения показывает алкогольное', async () => {
    const user = userEvent.setup()
    mockCatalogApi()
    renderApp('/ru')
    await user.click(await screen.findByRole('button', { name: 'Показать алкогольные' }))
    await user.click(screen.getByRole('button', { name: 'Да, мне есть 18' }))
    expect(await screen.findByText('В базе 444 коктейля')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Показать алкогольные' })).not.toBeInTheDocument()
  })

  it('после «Нет» алкогольное остаётся скрытым', async () => {
    const user = userEvent.setup()
    mockCatalogApi()
    renderApp('/ru')
    await user.click(await screen.findByRole('button', { name: 'Показать алкогольные' }))
    await user.click(screen.getByRole('button', { name: 'Нет' }))
    expect(screen.getByText('В базе 44 коктейля')).toBeInTheDocument()
    expect(localStorage.getItem(STORAGE_KEYS.ageGate)).toBe('declined')
  })

  it('после «Да» фокус переходит на содержимое, а не теряется', async () => {
    const user = userEvent.setup()
    mockCatalogApi()
    renderApp('/ru')
    await user.click(await screen.findByRole('button', { name: 'Показать алкогольные' }))
    await user.click(screen.getByRole('button', { name: 'Да, мне есть 18' }))
    expect(document.getElementById('main')).toHaveFocus()
  })

  it('пока открыта модалка, остальная страница недоступна', async () => {
    const user = userEvent.setup()
    mockCatalogApi()
    const { container } = renderApp('/ru')
    await user.click(await screen.findByRole('button', { name: 'Показать алкогольные' }))
    expect(container).toHaveAttribute('inert')
    expect(screen.getByRole('dialog').closest('[inert]')).toBeNull()
    await user.click(screen.getByRole('button', { name: 'Нет' }))
    expect(container).not.toHaveAttribute('inert')
  })

  it('переход на другую страницу закрывает модалку', async () => {
    const user = userEvent.setup()
    mockCatalogApi()
    const { router } = renderApp('/ru')
    await user.click(await screen.findByRole('button', { name: 'Показать алкогольные' }))
    await act(() => router.navigate('/ru/about'))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(document.body.style.overflow).toBe('')
  })

  it('ошибка сервера показывается без падения', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response('{"detail":"Internal error"}', { status: 500 })),
    )
    renderApp('/ru')
    expect(await screen.findByText('Не удалось связаться с сервером.')).toBeInTheDocument()
  })
})
