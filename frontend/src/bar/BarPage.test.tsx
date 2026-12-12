import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { STORAGE_KEYS } from '../lib/storage'
import { mockCatalogApi, renderApp } from '../test/render'

afterEach(() => vi.unstubAllGlobals())

const setBar = (slugs: string[]) => localStorage.setItem(STORAGE_KEYS.bar, JSON.stringify(slugs))

describe('«Мой бар»', () => {
  it('пустой бар — подсказка, выбор ингредиента сохраняет и подбирает', async () => {
    const user = userEvent.setup()
    mockCatalogApi()
    renderApp('/ru/bar')
    expect(
      await screen.findByText('Добавьте ингредиенты — здесь появятся коктейли.'),
    ).toBeInTheDocument()
    await user.click(await screen.findByRole('button', { name: 'Лайм', pressed: false }))
    expect(JSON.parse(localStorage.getItem(STORAGE_KEYS.bar)!)).toEqual(['lime'])
    expect(screen.getByRole('button', { name: 'Лайм', pressed: true })).toBeInTheDocument()
    expect(await screen.findByRole('link', { name: 'Безалкогольный мохито' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Можно приготовить: 1 коктейль' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    // Шапка показывает, сколько в баре.
    expect(screen.getByText('(1 ингредиент в баре)')).toBeInTheDocument()
  })

  it('группа «не хватает 1» — в URL; «+» добавляет недостающее', async () => {
    const user = userEvent.setup()
    localStorage.setItem(STORAGE_KEYS.ageGate, 'confirmed')
    setBar(['white-rum'])
    const fetchMock = mockCatalogApi()
    const { router } = renderApp('/ru/bar')
    await user.click(await screen.findByRole('button', { name: 'Не хватает 1: 1 коктейль' }))
    expect(router.state.location.search).toBe('?group=1')
    const card = (await screen.findByRole('link', { name: 'Мохито' })).closest('article')!
    expect(within(card).getByText('Не хватает:')).toBeInTheDocument()
    await user.click(within(card).getByRole('button', { name: 'Добавить «Мята» в бар' }))
    expect(JSON.parse(localStorage.getItem(STORAGE_KEYS.bar)!)).toEqual(['white-rum', 'mint'])
    // Кнопка уходит вместе с карточкой: объявляем и держим фокус на заголовке.
    expect(screen.getByText('Добавлено в бар: Мята')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Что приготовить' })).toHaveFocus()
    // Подбор перезапрашивается с новым баром.
    const matchBodies = () =>
      fetchMock.mock.calls
        .filter(([url]) => String(url).includes('/match'))
        .map(([, init]) => JSON.parse(String(init?.body)).ingredients)
    await waitFor(() => expect(matchBodies().at(-1)).toEqual(['mint', 'white-rum']))
  })

  it('без 18+ алкогольное в баре не показывается по имени', async () => {
    setBar(['lime', 'white-rum'])
    mockCatalogApi()
    renderApp('/ru/bar')
    expect(
      await screen.findByText('ещё 1 алкогольный скрыт до подтверждения 18+'),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Убрать «Лайм» из бара' })).toBeInTheDocument()
  })

  it('очистка с подтверждением и отменой', async () => {
    const user = userEvent.setup()
    setBar(['lime'])
    mockCatalogApi()
    renderApp('/ru/bar')
    await user.click(await screen.findByRole('button', { name: 'Очистить бар' }))
    expect(screen.getByRole('button', { name: 'Да, очистить' })).toHaveFocus()
    await user.click(screen.getByRole('button', { name: 'Да, очистить' }))
    expect(localStorage.getItem(STORAGE_KEYS.bar)).toBeNull()
    expect(screen.getByRole('button', { name: 'Вернуть' })).toHaveFocus()
    await user.click(screen.getByRole('button', { name: 'Вернуть' }))
    expect(JSON.parse(localStorage.getItem(STORAGE_KEYS.bar)!)).toEqual(['lime'])
    expect(screen.getByRole('heading', { name: /В баре/ })).toHaveFocus()
  })

  it('после очистки и новой работы с баром «Вернуть» не всплывает', async () => {
    const user = userEvent.setup()
    setBar(['lime'])
    mockCatalogApi()
    renderApp('/ru/bar')
    await user.click(await screen.findByRole('button', { name: 'Очистить бар' }))
    await user.click(screen.getByRole('button', { name: 'Да, очистить' }))
    await user.click(await screen.findByRole('button', { name: 'Лайм', pressed: false }))
    await user.click(await screen.findByRole('button', { name: 'Убрать «Лайм» из бара' }))
    expect(screen.getByRole('heading', { name: /В баре/ })).toHaveFocus()
    expect(screen.queryByRole('button', { name: 'Вернуть' })).not.toBeInTheDocument()
  })

  it('с 18+ пропавшие из каталога ингредиенты можно убрать', async () => {
    const user = userEvent.setup()
    localStorage.setItem(STORAGE_KEYS.ageGate, 'confirmed')
    setBar(['lime', 'no-such-thing'])
    mockCatalogApi()
    renderApp('/ru/bar')
    expect(await screen.findByText(/1 ингредиент пропал из каталога/)).toBeInTheDocument()
    expect(screen.queryByText(/скрыт до подтверждения/)).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Убрать' }))
    expect(JSON.parse(localStorage.getItem(STORAGE_KEYS.bar)!)).toEqual(['lime'])
  })

  it('страница за пределами после изменения бара — на последнюю', async () => {
    setBar(['lime'])
    mockCatalogApi()
    const { router } = renderApp('/ru/bar?page=3')
    expect(await screen.findByRole('link', { name: 'Безалкогольный мохито' })).toBeInTheDocument()
    expect(router.state.location.search).toBe('')
  })
})

describe('бар на других страницах', () => {
  it('карточка ингредиента: добавить и убрать', async () => {
    const user = userEvent.setup()
    mockCatalogApi()
    renderApp('/ru/ingredients/lime')
    const toggle = await screen.findByRole('button', { name: 'Добавить в мой бар' })
    await user.click(toggle)
    // Та же кнопка, теперь нажата — фокус остаётся на ней.
    expect(screen.getByRole('button', { name: 'Есть в баре', pressed: true })).toBe(toggle)
    expect(toggle).toHaveFocus()
    await user.click(toggle)
    expect(localStorage.getItem(STORAGE_KEYS.bar)).toBeNull()
  })

  it('рецепт отмечает, что есть в баре и какая замена', async () => {
    setBar(['soda', 'lemon'])
    mockCatalogApi()
    renderApp('/ru/cocktails/virgin-mojito')
    const list = within(
      (await screen.findByRole('heading', { name: 'Ингредиенты' })).closest('section')!,
    )
    const row = (name: string) => list.getByRole('link', { name }).closest('li')!
    expect(row('Содовая')).toHaveTextContent('есть в баре')
    expect(row('Лайм')).toHaveTextContent('в баре есть замена: Лимон')
    expect(row('Мята')).not.toHaveTextContent('есть в баре')
  })

  it('главная: блок «Из моего бара»', async () => {
    setBar(['lime'])
    mockCatalogApi()
    renderApp('/ru')
    const block = await screen.findByRole('region', { name: 'Из моего бара' })
    expect(
      await within(block).findByRole('link', { name: 'Безалкогольный мохито' }),
    ).toBeInTheDocument()
  })

  it('главная без бара — приглашение', async () => {
    mockCatalogApi()
    renderApp('/ru')
    const block = await screen.findByRole('region', { name: 'Из моего бара' })
    expect(within(block).getByRole('link', { name: 'Открыть «Мой бар»' })).toHaveAttribute(
      'href',
      '/ru/bar',
    )
  })
})
