import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { STORAGE_KEYS } from '../lib/storage'
import { USER } from '../test/mockApi'
import { mockCatalogApi, renderApp } from '../test/render'

afterEach(() => {
  vi.unstubAllGlobals()
  localStorage.clear()
})

const calls = (fetchMock: ReturnType<typeof mockCatalogApi>, path: string, method: string) =>
  fetchMock.mock.calls.filter(
    ([input, init]) =>
      new URL(String(input), 'http://localhost').pathname === `/api/v1${path}` &&
      (init?.method ?? 'GET') === method,
  )

type User = ReturnType<typeof userEvent.setup>

async function chooseIngredient(user: User, number: number, query: string, name: string) {
  await user.type(screen.getByLabelText(`Ингредиент ${number}`), query)
  await user.click(await screen.findByRole('button', { name }))
}

async function createRecipe(user: User, name = 'Садовый физз') {
  await user.type(await screen.findByLabelText('Название'), name)
  await chooseIngredient(user, 1, 'Лай', 'Лайм')
  await user.type(screen.getByLabelText('Количество для ингредиента 1'), '20')
  await user.type(screen.getByLabelText('Шаг 1'), 'Смешать.')
  await user.click(screen.getByRole('button', { name: 'Создать рецепт' }))
}

describe('мои рецепты', () => {
  it('гостю — предложение войти', async () => {
    mockCatalogApi()
    renderApp('/ru/my-recipes')
    expect(await screen.findByRole('heading', { name: 'Мои рецепты' })).toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: 'Войти' }).length).toBeGreaterThan(0)
  })

  it('новый рецепт: сохраняется и открывается его карточка с правкой', async () => {
    const user = userEvent.setup()
    const fetchMock = mockCatalogApi({ user: USER })
    const { router } = renderApp('/ru/my-recipes/new')
    await createRecipe(user)
    await waitFor(() =>
      // Мок строит slug только из латиницы (сервер транслитерирует).
      expect(router.state.location.pathname).toBe('/ru/cocktails/item--u1'),
    )
    const [, init] = calls(fetchMock, '/me/recipes', 'POST')[0]
    expect(JSON.parse(String(init?.body))).toEqual({
      locale: 'ru',
      name: 'Садовый физз',
      description: null,
      instructions: ['Смешать.'],
      glass: null,
      method: null,
      difficulty: null,
      ingredients: [{ ingredient: 'lime', amount: 20, unit: 'ml', is_optional: false }],
    })
    expect(await screen.findByRole('heading', { name: 'Садовый физз' })).toBeInTheDocument()
    expect(screen.getByText('Мой рецепт')).toBeInTheDocument()
    await user.click(screen.getByRole('link', { name: 'Изменить рецепт' }))
    expect(await screen.findByLabelText('Название')).toHaveValue('Садовый физз')
  })

  it('без названия и ингредиента — подсказки, запрос не уходит', async () => {
    const user = userEvent.setup()
    const fetchMock = mockCatalogApi({ user: USER })
    renderApp('/ru/my-recipes/new')
    await user.click(await screen.findByRole('button', { name: 'Создать рецепт' }))
    expect(await screen.findByText('Заполните поле.')).toBeInTheDocument()
    expect(screen.getByText('Выберите ингредиент.')).toBeInTheDocument()
    expect(screen.getByLabelText('Название')).toHaveAttribute('aria-invalid', 'true')
    expect(calls(fetchMock, '/me/recipes', 'POST')).toHaveLength(0)
  })

  it('количество без единицы и повтор ингредиента не проходят', async () => {
    const user = userEvent.setup()
    mockCatalogApi({ user: USER })
    renderApp('/ru/my-recipes/new')
    await user.type(await screen.findByLabelText('Название'), 'Двойной лайм')
    await chooseIngredient(user, 1, 'Лай', 'Лайм')
    await user.type(screen.getByLabelText('Количество для ингредиента 1'), '20')
    await user.selectOptions(screen.getByLabelText('Единица для ингредиента 1'), '')
    await user.click(screen.getByRole('button', { name: 'Добавить ингредиент' }))
    await chooseIngredient(user, 2, 'Лай', 'Лайм')
    await user.click(screen.getByRole('button', { name: 'Создать рецепт' }))
    expect(await screen.findByText('Укажите единицу.')).toBeInTheDocument()
    expect(screen.getByText('Этот ингредиент уже есть в рецепте.')).toBeInTheDocument()
  })

  it('свой ингредиент создаётся прямо из формы', async () => {
    localStorage.setItem(STORAGE_KEYS.ageGate, 'confirmed')
    const user = userEvent.setup()
    const fetchMock = mockCatalogApi({ user: USER })
    renderApp('/ru/my-recipes/new')
    await user.type(await screen.findByLabelText('Ингредиент 1'), 'Elderflower')
    expect(await screen.findByText('Ничего не найдено.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Создать свой ингредиент «Elderflower»' }))
    expect(screen.getByLabelText('Название ингредиента')).toHaveFocus()
    await user.click(screen.getByLabelText('Алкогольный'))
    await user.type(screen.getByLabelText('Крепость, %'), '20')
    await user.click(screen.getByRole('button', { name: 'Создать' }))
    // Выбран сразу; фокус — на «Сменить», а не в начале страницы.
    expect(await screen.findByRole('button', { name: 'Сменить ингредиент 1' })).toHaveFocus()
    expect(screen.getByText('мой')).toBeInTheDocument()
    const [, init] = calls(fetchMock, '/me/ingredients', 'POST')[0]
    expect(JSON.parse(String(init?.body))).toEqual({
      locale: 'ru',
      name: 'Elderflower',
      category: null,
      is_alcoholic: true,
      abv: 20,
    })
  })

  it('список: правка, удаление с подтверждением; занятый ингредиент не удаляется', async () => {
    const user = userEvent.setup()
    mockCatalogApi({ user: USER })
    const { router } = renderApp('/ru/my-recipes/new')
    await user.type(await screen.findByLabelText('Название'), 'Garden')
    await user.type(screen.getByLabelText('Ингредиент 1'), 'Cordial')
    await user.click(
      await screen.findByRole('button', { name: 'Создать свой ингредиент «Cordial»' }),
    )
    await user.click(screen.getByRole('button', { name: 'Создать' }))
    await screen.findByRole('button', { name: 'Сменить ингредиент 1' })
    await user.click(screen.getByRole('button', { name: 'Создать рецепт' }))
    await screen.findByText('Мой рецепт')

    await router.navigate('/ru/my-recipes')
    const ingredients = await screen.findByRole('region', { name: 'Мои ингредиенты' })
    expect(await within(ingredients).findByText('в 1 рецепте')).toBeInTheDocument()
    await user.click(within(ingredients).getByRole('button', { name: 'Удалить «Cordial»' }))
    await user.click(within(ingredients).getByRole('button', { name: 'Да, удалить' }))
    expect(await within(ingredients).findByRole('alert')).toHaveTextContent(
      'Ингредиент есть в ваших рецептах',
    )

    await user.click(screen.getByRole('button', { name: 'Удалить «Garden»' }))
    const yes = screen.getByRole('button', { name: 'Да, удалить' })
    expect(yes).toHaveFocus()
    await user.click(screen.getByRole('button', { name: 'Отмена' }))
    expect(screen.getByRole('button', { name: 'Удалить «Garden»' })).toHaveFocus()
    await user.click(screen.getByRole('button', { name: 'Удалить «Garden»' }))
    await user.click(screen.getByRole('button', { name: 'Да, удалить' }))
    expect(await screen.findByText('Своих рецептов пока нет.')).toBeInTheDocument()
    // Ингредиент освободился: устаревшая ошибка пропала, удаление проходит.
    expect(await within(ingredients).findByText('не используется')).toBeInTheDocument()
    expect(within(ingredients).queryByRole('alert')).not.toBeInTheDocument()
    await user.click(within(ingredients).getByRole('button', { name: 'Удалить «Cordial»' }))
    await user.click(within(ingredients).getByRole('button', { name: 'Да, удалить' }))
    await waitFor(() => expect(within(ingredients).queryByText('Cordial')).not.toBeInTheDocument())
    expect(screen.queryByRole('link', { name: 'Изменить «Garden»' })).not.toBeInTheDocument()
  })

  it('правка рецепта: форма заполняется, всё уходит обратно в PUT', async () => {
    const user = userEvent.setup()
    const fetchMock = mockCatalogApi({ user: USER })
    const { router } = renderApp('/ru/my-recipes/new')
    await user.type(await screen.findByLabelText('Название'), 'Fizz')
    await chooseIngredient(user, 1, 'Лай', 'Лайм')
    await user.type(screen.getByLabelText('Количество для ингредиента 1'), '1,25')
    await user.selectOptions(screen.getByLabelText('Единица для ингредиента 1'), 'tsp')
    await user.click(screen.getByRole('button', { name: 'Добавить ингредиент' }))
    await user.type(screen.getByLabelText('Ингредиент 2'), 'Cordial')
    await user.click(
      await screen.findByRole('button', { name: 'Создать свой ингредиент «Cordial»' }),
    )
    await user.click(screen.getByRole('button', { name: 'Создать' }))
    await screen.findByRole('button', { name: 'Сменить ингредиент 2' })
    await user.selectOptions(screen.getByLabelText('Единица для ингредиента 2'), 'top')
    await user.click(screen.getAllByRole('checkbox', { name: 'Необязательный' })[1])
    await user.type(screen.getByLabelText('Шаг 1'), 'Встряхнуть.{Enter}Процедить.')
    await user.click(screen.getByRole('button', { name: 'Создать рецепт' }))
    await screen.findByText('Мой рецепт')

    await user.click(screen.getByRole('link', { name: 'Изменить рецепт' }))
    expect(await screen.findByLabelText('Название')).toHaveValue('Fizz')
    expect(screen.getByLabelText('Количество для ингредиента 1')).toHaveValue('1.25')
    expect(screen.getByLabelText('Единица для ингредиента 2')).toHaveValue('top')
    expect(screen.getByLabelText('Шаг 1')).toHaveValue('Встряхнуть.\nПроцедить.')
    await user.clear(screen.getByLabelText('Название'))
    await user.type(screen.getByLabelText('Название'), 'Fizz 2')
    await user.click(screen.getByRole('button', { name: 'Сохранить' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/ru/cocktails/fizz--u1'))
    // Свой ингредиент создан раньше рецепта: в моке у рецепта id 2.
    const [, init] = calls(fetchMock, '/me/recipes/2', 'PUT')[0]
    expect(JSON.parse(String(init?.body))).toMatchObject({
      name: 'Fizz 2',
      instructions: ['Встряхнуть.\nПроцедить.'],
      ingredients: [
        { ingredient: 'lime', amount: 1.25, unit: 'tsp', is_optional: false },
        { ingredient: 'cordial--u1', amount: null, unit: 'top', is_optional: true },
      ],
    })
  })

  it('три знака после запятой и уход с несохранённой формой', async () => {
    const user = userEvent.setup()
    mockCatalogApi({ user: USER })
    const { router } = renderApp('/ru/my-recipes/new')
    await user.type(await screen.findByLabelText('Название'), 'Fizz')
    await chooseIngredient(user, 1, 'Лай', 'Лайм')
    const amount = screen.getByLabelText('Количество для ингредиента 1')
    await user.type(amount, '0.125')
    await user.click(screen.getByRole('button', { name: 'Создать рецепт' }))
    expect(await screen.findByText('Не больше двух знаков после запятой.')).toBeInTheDocument()
    expect(amount).toHaveAccessibleDescription('Не больше двух знаков после запятой.')

    await user.click(screen.getByRole('link', { name: 'Все мои рецепты' }))
    expect(await screen.findByText(/несохранённые изменения/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Остаться' }))
    expect(router.state.location.pathname).toBe('/ru/my-recipes/new')
    await user.click(screen.getByRole('link', { name: 'Все мои рецепты' }))
    await user.click(await screen.findByRole('button', { name: 'Уйти без сохранения' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/ru/my-recipes'))
  })

  it('без 18+: подсказка в форме, алкогольный свой ингредиент не создать', async () => {
    const user = userEvent.setup()
    mockCatalogApi({ user: USER })
    renderApp('/ru/my-recipes/new')
    expect(await screen.findByText(/только безалкогольные/i)).toBeInTheDocument()
    await user.type(screen.getByLabelText('Ингредиент 1'), 'Cordial')
    await user.click(
      await screen.findByRole('button', { name: 'Создать свой ингредиент «Cordial»' }),
    )
    expect(screen.queryByLabelText('Алкогольный')).not.toBeInTheDocument()
  })

  it('свой ингредиент правится в списке', async () => {
    const user = userEvent.setup()
    mockCatalogApi({ user: USER })
    const { router } = renderApp('/ru/my-recipes/new')
    await user.type(await screen.findByLabelText('Ингредиент 1'), 'Cordail')
    await user.click(
      await screen.findByRole('button', { name: 'Создать свой ингредиент «Cordail»' }),
    )
    await user.click(screen.getByRole('button', { name: 'Создать' }))
    await screen.findByRole('button', { name: 'Сменить ингредиент 1' })
    await router.navigate('/ru/my-recipes')
    await user.click(await screen.findByRole('button', { name: 'Уйти без сохранения' }))
    const ingredients = await screen.findByRole('region', { name: 'Мои ингредиенты' })
    await user.click(await within(ingredients).findByRole('button', { name: 'Изменить «Cordail»' }))
    const name = within(ingredients).getByLabelText('Название ингредиента')
    expect(name).toHaveFocus()
    await user.clear(name)
    await user.type(name, 'Cordial')
    await user.click(within(ingredients).getByRole('button', { name: 'Сохранить' }))
    expect(await within(ingredients).findByRole('link', { name: 'Cordial' })).toBeInTheDocument()
    expect(within(ingredients).getByRole('button', { name: 'Изменить «Cordial»' })).toHaveFocus()
  })

  it('пропавший ингредиент подсвечивается в строке; «.5» — допустимое количество', async () => {
    const user = userEvent.setup()
    const fetchMock = mockCatalogApi({ user: USER })
    renderApp('/ru/my-recipes/new')
    await user.type(await screen.findByLabelText('Название'), 'Half')
    await chooseIngredient(user, 1, 'Лай', 'Лайм')
    await user.type(screen.getByLabelText('Количество для ингредиента 1'), '.5')
    // Сервер сообщает, что лайма больше нет.
    const original = fetchMock.getMockImplementation()!
    fetchMock.mockImplementation(async (input, init) =>
      init?.method === 'POST' && String(input).includes('/me/recipes')
        ? new Response(
            JSON.stringify({ detail: { code: 'unknown_ingredient', values: ['lime'] } }),
            { status: 422 },
          )
        : original(input, init),
    )
    await user.click(screen.getByRole('button', { name: 'Создать рецепт' }))
    const change = await screen.findByRole('button', { name: 'Сменить ингредиент 1' })
    await waitFor(() => expect(change).toHaveFocus())
    expect(change).toHaveAttribute('aria-invalid', 'true')
    expect(change).toHaveAccessibleDescription('Этот ингредиент недоступен — выберите другой.')
    const [, init] = calls(fetchMock, '/me/recipes', 'POST')[0]
    expect(JSON.parse(String(init?.body)).ingredients[0].amount).toBe(0.5)
  })

  it('после удаления рецепта фокус — на заголовке страницы', async () => {
    const user = userEvent.setup()
    mockCatalogApi({ user: USER })
    const { router } = renderApp('/ru/my-recipes/new')
    await createRecipe(user, 'Gone')
    await screen.findByText('Мой рецепт')
    await router.navigate('/ru/my-recipes')
    await user.click(await screen.findByRole('button', { name: 'Удалить «Gone»' }))
    expect(screen.getByRole('group', { name: 'Удалить «Gone»' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Да, удалить' }))
    await waitFor(() =>
      expect(screen.getByRole('heading', { level: 1, name: 'Мои рецепты' })).toHaveFocus(),
    )
  })

  it('чужой или несуществующий рецепт — «не найден»', async () => {
    mockCatalogApi({ user: USER })
    renderApp('/ru/my-recipes/999/edit')
    expect(await screen.findByText('Рецепт не найден.')).toBeInTheDocument()
  })
})
