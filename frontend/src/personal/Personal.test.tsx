import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { STORAGE_KEYS } from '../lib/storage'
import { USER } from '../test/mockApi'
import { mockCatalogApi, renderApp } from '../test/render'

afterEach(() => vi.unstubAllGlobals())

const calls = (fetchMock: ReturnType<typeof mockCatalogApi>, path: string) =>
  fetchMock.mock.calls
    .filter(([input]) => new URL(String(input), 'http://localhost').pathname === `/api/v1${path}`)
    .map(([, init]) => ({
      method: init?.method ?? 'GET',
      body: init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : null,
    }))

describe('бар вошедшего', () => {
  it('берётся с сервера и меняется там же, localStorage не трогается', async () => {
    const user = userEvent.setup()
    const fetchMock = mockCatalogApi({ user: USER, serverBar: ['mint'] })
    renderApp('/ru/bar')
    expect(await screen.findByText(/1 ингредиент в баре/)).toBeInTheDocument()
    await user.click(await screen.findByRole('button', { name: 'Лайм', pressed: false }))
    expect(screen.getByRole('button', { name: 'Лайм', pressed: true })).toBeInTheDocument()
    await waitFor(() =>
      expect(calls(fetchMock, '/me/bar/lime')).toEqual([{ method: 'PUT', body: null }]),
    )
    expect(screen.getByText(/2 ингредиента в баре/)).toBeInTheDocument()
    expect(localStorage.getItem(STORAGE_KEYS.bar)).toBeNull()

    await user.click(screen.getByRole('button', { name: 'Лайм', pressed: true }))
    await waitFor(() => expect(calls(fetchMock, '/me/bar/lime').at(-1)?.method).toBe('DELETE'))
    expect(await screen.findByText(/1 ингредиент в баре/)).toBeInTheDocument()
  })
})

describe('карточка коктейля', () => {
  it('гость видит приглашение войти, а не кнопки', async () => {
    mockCatalogApi()
    renderApp('/ru/cocktails/virgin-mojito')
    expect(await screen.findByText(/Войдите, чтобы добавлять в избранное/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'В избранное' })).not.toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: 'Недостающее — в список покупок' }),
    ).not.toBeInTheDocument()
  })

  it('избранное, оценка и заметка сохраняются', async () => {
    const user = userEvent.setup()
    const fetchMock = mockCatalogApi({ user: USER })
    renderApp('/ru/cocktails/virgin-mojito')

    await user.click(await screen.findByRole('button', { name: 'В избранное', pressed: false }))
    expect(await screen.findByRole('button', { name: 'В избранном', pressed: true })).toBeVisible()
    expect(calls(fetchMock, '/me/favorites/virgin-mojito')).toEqual([{ method: 'PUT', body: null }])

    const stars = screen.getByRole('group', { name: 'Оценка' })
    await user.click(within(stars).getByRole('button', { name: '4 из 5' }))
    await waitFor(() =>
      expect(within(stars).getByRole('button', { name: '4 из 5' })).toHaveAttribute(
        'aria-pressed',
        'true',
      ),
    )
    expect(calls(fetchMock, '/me/ratings/virgin-mojito')[0].body).toEqual({
      rating: 4,
      note: null,
    })

    await user.type(screen.getByLabelText('Заметка'), '  Больше мяты ')
    await user.click(screen.getByRole('button', { name: 'Сохранить заметку' }))
    expect(await screen.findByText('Сохранено.')).toBeInTheDocument()
    expect(calls(fetchMock, '/me/ratings/virgin-mojito')[1].body).toEqual({
      rating: 4,
      note: '  Больше мяты ',
    })
    // Показывается сохранённое сервером (без лишних пробелов).
    expect(screen.getByLabelText('Заметка')).toHaveValue('Больше мяты')
    expect(screen.getByRole('button', { name: 'Сохранить заметку' })).toBeDisabled()
  })

  it('недостающее уходит в список покупок', async () => {
    const user = userEvent.setup()
    const fetchMock = mockCatalogApi({ user: USER })
    renderApp('/ru/cocktails/virgin-mojito')
    await user.click(await screen.findByRole('button', { name: 'Недостающее — в список покупок' }))
    expect(await screen.findByText(/В список покупок добавлен 1 ингредиент/)).toBeInTheDocument()
    expect(calls(fetchMock, '/me/shopping-list')[0]).toEqual({
      method: 'POST',
      body: { cocktails: ['virgin-mojito'] },
    })
    // Второй раз добавлять нечего.
    await user.click(screen.getByRole('button', { name: 'Недостающее — в список покупок' }))
    expect(await screen.findByText(/Всё нужное уже есть/)).toBeInTheDocument()
  })
})

describe('страницы', () => {
  it('избранное и список покупок — только после входа', async () => {
    mockCatalogApi()
    renderApp('/ru/favorites')
    expect(await screen.findByText('Эта страница доступна после входа.')).toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: 'Войти' })[1]).toHaveAttribute(
      'href',
      '/ru/login?next=%2Fru%2Ffavorites',
    )
    // Ссылок на личные страницы у гостя в шапке нет.
    expect(screen.queryByRole('link', { name: 'Избранное' })).not.toBeInTheDocument()
  })

  it('избранное показывает добавленное', async () => {
    const user = userEvent.setup()
    mockCatalogApi({ user: USER })
    renderApp('/ru/favorites')
    expect(await screen.findByText(/Пока пусто/)).toBeInTheDocument()
    await user.click(screen.getByRole('link', { name: 'Коктейли' }))
    await user.click(await screen.findByRole('link', { name: 'Безалкогольный мохито' }))
    await user.click(await screen.findByRole('button', { name: 'В избранное' }))
    await screen.findByRole('button', { name: 'В избранном' })
    await user.click(screen.getByRole('link', { name: 'Избранное' }))
    expect(
      await screen.findByRole('heading', { name: 'Безалкогольный мохито' }),
    ).toBeInTheDocument()
  })

  it('список покупок: по категориям, «куплено» переносит в бар', async () => {
    const user = userEvent.setup()
    localStorage.setItem(STORAGE_KEYS.ageGate, 'confirmed')
    const fetchMock = mockCatalogApi({ user: { ...USER, age_confirmed: true } })
    renderApp('/ru/cocktails/mojito')
    await user.click(await screen.findByRole('button', { name: 'Недостающее — в список покупок' }))
    await screen.findByText(/добавлено 3 ингредиента/)
    await user.click(screen.getByRole('link', { name: 'Открыть список' }))

    const group = await screen.findByRole('region', { name: 'Фрукты и зелень' })
    expect(within(group).getAllByRole('listitem')).toHaveLength(3)
    const mint = within(group).getByRole('link', { name: 'Мята' }).closest('li')!
    expect(within(mint).getByRole('link', { name: 'Мохито' })).toBeInTheDocument()

    await user.click(within(mint).getByRole('button', { name: 'Куплено: «Мята» — добавить в бар' }))
    expect(await screen.findByText('«Мята» теперь в баре.')).toBeInTheDocument()
    await waitFor(() => expect(within(group).getAllByRole('listitem')).toHaveLength(2))
    expect(screen.getByRole('heading', { name: 'Список покупок' })).toHaveFocus()
    expect(calls(fetchMock, '/me/shopping-list/mint/bought')).toHaveLength(1)
    expect(await screen.findByText(/1 ингредиент в баре/)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Убрать «Лайм» из списка' }))
    expect(await screen.findByText('«Лайм» убрано из списка.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Очистить список' }))
    await user.click(screen.getByRole('button', { name: 'Да, очистить' }))
    expect(await screen.findByText(/Список пуст/)).toBeInTheDocument()
  })

  it('полный бар — «куплено» объясняет, почему не вышло', async () => {
    const user = userEvent.setup()
    localStorage.setItem(STORAGE_KEYS.ageGate, 'confirmed')
    mockCatalogApi({ user: { ...USER, age_confirmed: true }, barLimit: 0 })
    renderApp('/ru/cocktails/virgin-mojito')
    await user.click(await screen.findByRole('button', { name: 'Недостающее — в список покупок' }))
    await user.click(await screen.findByRole('link', { name: 'Открыть список' }))
    await user.click(
      await screen.findByRole('button', { name: 'Куплено: «Лайм» — добавить в бар' }),
    )
    expect(await screen.findByText(/Бар заполнен/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Лайм' })).toBeInTheDocument()
  })

  it('из подбора недостающее — в список покупок', async () => {
    const user = userEvent.setup()
    localStorage.setItem(STORAGE_KEYS.ageGate, 'confirmed')
    const fetchMock = mockCatalogApi({
      user: { ...USER, age_confirmed: true },
      serverBar: ['white-rum'],
    })
    renderApp('/ru/bar?group=1')
    const card = (await screen.findByRole('link', { name: 'Мохито' })).closest('article')!
    await user.click(
      within(card).getByRole('button', { name: 'Недостающее для «Мохито» — в список покупок' }),
    )
    // Кнопка сменилась ссылкой на список — фокус на ней, а не в начале страницы.
    expect(
      await within(card).findByRole('link', { name: /Добавлено в список покупок/ }),
    ).toHaveFocus()
    expect(calls(fetchMock, '/me/shopping-list')[0].body).toEqual({ cocktails: ['mojito'] })
  })

  it('звезда не стирает несохранённую заметку', async () => {
    const user = userEvent.setup()
    mockCatalogApi({ user: USER })
    renderApp('/ru/cocktails/virgin-mojito')
    await user.type(await screen.findByLabelText('Заметка'), 'Черновик')
    await user.click(screen.getByRole('button', { name: '5 из 5' }))
    await waitFor(() =>
      expect(screen.getByRole('button', { name: '5 из 5' })).toHaveAttribute(
        'aria-pressed',
        'true',
      ),
    )
    expect(screen.getByLabelText('Заметка')).toHaveValue('Черновик')
    expect(screen.getByRole('button', { name: 'Сохранить заметку' })).toBeEnabled()
  })

  it('полный список покупок — понятное сообщение', async () => {
    const user = userEvent.setup()
    mockCatalogApi({ user: USER, shoppingLimit: 0 })
    renderApp('/ru/cocktails/virgin-mojito')
    await user.click(await screen.findByRole('button', { name: 'Недостающее — в список покупок' }))
    expect(await screen.findByText(/Список покупок заполнен/)).toBeInTheDocument()
  })

  it('ингредиент из списка покупок отмечен в рецепте', async () => {
    const user = userEvent.setup()
    mockCatalogApi({ user: USER })
    renderApp('/ru/cocktails/virgin-mojito')
    const line = (await screen.findByRole('link', { name: 'Лайм' })).closest('li')!
    expect(within(line).queryByText(/в списке покупок/)).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Недостающее — в список покупок' }))
    expect(await within(line).findByText(/в списке покупок/)).toBeInTheDocument()
  })

  it('запись бара не прошла — отметка откатывается, причина видна', async () => {
    const user = userEvent.setup()
    mockCatalogApi({ user: USER, serverBar: ['mint'], barLimit: 1 })
    renderApp('/ru/bar')
    await user.click(await screen.findByRole('button', { name: 'Лайм', pressed: false }))
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'В баре может быть не больше 100 ингредиентов.',
    )
    expect(await screen.findByRole('button', { name: 'Лайм', pressed: false })).toBeInTheDocument()
  })
})
