import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { STORAGE_KEYS } from '../lib/storage'
import { PASSWORD, USER } from '../test/mockApi'
import { mockCatalogApi, renderApp } from '../test/render'

/** Мок API, где часть ответов подменена: `override` возвращает Response или undefined. */
function mockWith(
  override: (path: string, method: string) => Response | undefined,
  options: Parameters<typeof mockCatalogApi>[0] = {},
) {
  const inner = mockCatalogApi(options)
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = new URL(String(input), 'http://localhost').pathname.replace('/api/v1', '')
    return override(path, init?.method ?? 'GET') ?? inner(input, init)
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

const reply = (body: unknown, status: number) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

afterEach(() => vi.unstubAllGlobals())

const calls = (fetchMock: ReturnType<typeof mockCatalogApi>, path: string) =>
  fetchMock.mock.calls
    .filter(([input]) => new URL(String(input), 'http://localhost').pathname === `/api/v1${path}`)
    .map(([, init]) => ({
      method: init?.method ?? 'GET',
      body: init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : null,
      headers: (init?.headers ?? {}) as Record<string, string>,
    }))

async function fillLogin(email: string, password: string) {
  const user = userEvent.setup()
  await user.type(await screen.findByLabelText('Email'), email)
  await user.type(screen.getByLabelText('Пароль'), password)
  await user.click(screen.getByRole('button', { name: 'Войти' }))
  return user
}

describe('вход', () => {
  it('гость видит «Войти» с возвратом на текущую страницу', async () => {
    mockCatalogApi()
    renderApp('/ru/bar')
    expect(await screen.findByRole('link', { name: 'Войти' })).toHaveAttribute(
      'href',
      '/ru/login?next=%2Fru%2Fbar',
    )
  })

  it('неверный пароль — ошибка; верный — вход и возврат', async () => {
    const fetchMock = mockCatalogApi()
    const { router } = renderApp('/ru/login?next=%2Fru%2Fbar')
    await fillLogin(USER.email, 'wrong password')
    expect(await screen.findByRole('alert')).toHaveTextContent('Неверный email или пароль.')
    const user = userEvent.setup()
    await user.clear(screen.getByLabelText('Пароль'))
    await user.type(screen.getByLabelText('Пароль'), PASSWORD)
    await user.click(screen.getByRole('button', { name: 'Войти' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/ru/bar'))
    expect(await screen.findByRole('link', { name: 'Анна' })).toHaveAttribute('href', '/ru/profile')
    // Изменяющий запрос несёт CSRF-токен.
    expect(calls(fetchMock, '/auth/login').at(-1)?.headers['X-CSRF-Token']).toBe('csrf')
  })

  it('чужой next не уводит с сайта', async () => {
    mockCatalogApi()
    const { router } = renderApp('/ru/login?next=%2F%2Fevil.example')
    await fillLogin(USER.email, PASSWORD)
    await waitFor(() => expect(router.state.location.pathname).toBe('/ru'))
  })

  it('email не подтверждён — можно отправить письмо ещё раз', async () => {
    const fetchMock = mockCatalogApi()
    renderApp('/ru/login')
    const user = await fillLogin('new@example.com', PASSWORD)
    expect(await screen.findByRole('alert')).toHaveTextContent('Email ещё не подтверждён')
    await user.click(screen.getByRole('button', { name: 'Отправить письмо ещё раз' }))
    expect(await screen.findByText('Письмо отправлено ещё раз.')).toBeInTheDocument()
    expect(calls(fetchMock, '/auth/resend-verification')[0].body).toEqual({
      email: 'new@example.com',
      locale: 'ru',
    })
  })

  it('кнопка Google — только если вход через Google настроен', async () => {
    mockCatalogApi({ google: true })
    renderApp('/ru/login?next=%2Fru%2Fbar')
    expect(await screen.findByRole('link', { name: 'Войти через Google' })).toHaveAttribute(
      'href',
      '/api/v1/auth/google/login?lang=ru&next=%2Fru%2Fbar',
    )
  })

  it('лимит попыток при возврате из Google — понятная ошибка', async () => {
    mockCatalogApi()
    renderApp('/ru/login?error=too_many_requests')
    expect(await screen.findByRole('alert')).toHaveTextContent('Слишком много попыток')
  })

  it('ошибка Google из адреса показывается', async () => {
    mockCatalogApi()
    renderApp('/ru/login?error=google')
    expect(await screen.findByRole('alert')).toHaveTextContent('Не удалось войти через Google')
    expect(screen.queryByRole('link', { name: 'Войти через Google' })).not.toBeInTheDocument()
  })

  it('при входе гостевой бар и 18+ переносятся в аккаунт', async () => {
    localStorage.setItem(STORAGE_KEYS.bar, JSON.stringify(['lime', 'mint']))
    localStorage.setItem(STORAGE_KEYS.ageGate, 'confirmed')
    const fetchMock = mockCatalogApi()
    renderApp('/ru/login')
    await fillLogin(USER.email, PASSWORD)
    await waitFor(() =>
      expect(calls(fetchMock, '/me/bar/merge')[0]?.body).toEqual({ ingredients: ['lime', 'mint'] }),
    )
    await waitFor(() => expect(calls(fetchMock, '/me/age-confirmation')).toHaveLength(1))
    await waitFor(() => expect(localStorage.getItem(STORAGE_KEYS.ageGate)).toBe('account'))
  })

  it('перенесённый гостевой бар очищается, дальше бар — серверный', async () => {
    localStorage.setItem(STORAGE_KEYS.bar, JSON.stringify(['lime', 'mint']))
    const fetchMock = mockCatalogApi({ user: USER })
    const first = renderApp('/ru')
    await waitFor(() => expect(calls(fetchMock, '/me/bar/merge')).toHaveLength(1))
    await waitFor(() => expect(localStorage.getItem(STORAGE_KEYS.bar)).toBeNull())
    // Счётчик в шапке — по серверному бару.
    expect(await screen.findByText(/2 ингредиента в баре/)).toBeInTheDocument()
    first.unmount()
    // Новая загрузка: переносить нечего.
    renderApp('/ru')
    await screen.findByText(/2 ингредиента в баре/)
    expect(calls(fetchMock, '/me/bar/merge')).toHaveLength(1)
  })

  it('единицы берутся из профиля, а не из браузера', async () => {
    localStorage.setItem(STORAGE_KEYS.units, 'oz')
    const fetchMock = mockCatalogApi({ user: USER })
    renderApp('/ru')
    await waitFor(() => expect(localStorage.getItem(STORAGE_KEYS.units)).toBeNull())
    expect(calls(fetchMock, '/me').filter((call) => call.method === 'PATCH')).toEqual([])
  })

  it('сессия кончилась на сервере — интерфейс выходит', async () => {
    const user = userEvent.setup()
    mockWith(
      (path, method) =>
        (path === '/me' && method === 'PATCH') || path === '/auth/refresh'
          ? reply({ detail: 'not_authenticated' }, 401)
          : undefined,
      { user: USER },
    )
    renderApp('/ru/profile')
    const settings = within(await screen.findByRole('region', { name: 'Настройки' }))
    await user.click(settings.getByRole('button', { name: 'Сохранить' }))
    expect(await screen.findByText('Войдите, чтобы открыть профиль.')).toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: 'Войти' })).toHaveLength(2)
  })

  it('ошибка повторной отправки письма показывается', async () => {
    const user = userEvent.setup()
    mockWith((path) =>
      path === '/auth/resend-verification'
        ? reply({ detail: 'too_many_requests' }, 429)
        : undefined,
    )
    renderApp('/ru/login')
    await fillLogin('new@example.com', PASSWORD)
    await user.click(await screen.findByRole('button', { name: 'Отправить письмо ещё раз' }))
    await waitFor(() =>
      expect(screen.getAllByRole('alert').at(-1)).toHaveTextContent('Слишком много попыток'),
    )
  })

  it('настройки профиля применяются при входе', async () => {
    mockCatalogApi({ user: { ...USER, theme: 'dark', units: 'oz', age_confirmed: true } })
    renderApp('/ru')
    await waitFor(() => expect(document.documentElement.dataset.theme).toBe('dark'))
    expect(localStorage.getItem(STORAGE_KEYS.units)).toBe('oz')
    // 18+ из аккаунта помечено как «из аккаунта»: при выходе оно забудется.
    expect(localStorage.getItem(STORAGE_KEYS.ageGate)).toBe('account')
  })
})

describe('регистрация, подтверждение, сброс', () => {
  it('регистрация → «проверьте почту»', async () => {
    const user = userEvent.setup()
    const fetchMock = mockCatalogApi()
    renderApp('/ru/register')
    await user.type(await screen.findByLabelText('Email'), 'new@example.com')
    await user.type(screen.getByLabelText('Пароль'), PASSWORD)
    await user.click(screen.getByRole('button', { name: 'Зарегистрироваться' }))
    expect(await screen.findByRole('heading', { name: 'Проверьте почту' })).toBeInTheDocument()
    expect(screen.getByText(/new@example\.com/)).toBeInTheDocument()
    expect(calls(fetchMock, '/auth/register')[0].body).toEqual({
      email: 'new@example.com',
      password: PASSWORD,
      display_name: null,
      locale: 'ru',
    })
  })

  it('ссылка из письма подтверждает и входит', async () => {
    mockCatalogApi()
    renderApp('/ru/verify-email?token=good-token')
    expect(await screen.findByText('Email подтверждён, вы вошли.')).toBeInTheDocument()
    expect(await screen.findByRole('link', { name: 'Анна' })).toBeInTheDocument()
  })

  it('токен из ссылки не остаётся в адресной строке', async () => {
    mockCatalogApi()
    const { router } = renderApp('/ru/verify-email?token=good-token')
    expect(await screen.findByText('Email подтверждён, вы вошли.')).toBeInTheDocument()
    expect(router.state.location.search).toBe('')
  })

  it('уже использованная ссылка подтверждения — предложение войти', async () => {
    mockCatalogApi()
    renderApp('/ru/verify-email?token=used-token')
    expect(await screen.findByRole('alert')).toHaveTextContent('уже подтверждён')
    // Кнопка входа в карточке (вторая — в шапке).
    expect(screen.getAllByRole('link', { name: 'Войти' })).toHaveLength(2)
  })

  it('негодная ссылка — понятная ошибка', async () => {
    mockCatalogApi()
    renderApp('/ru/verify-email?token=bad-token')
    expect(await screen.findByRole('alert')).toHaveTextContent('Ссылка недействительна')
  })

  it('сброс: запрос письма и новый пароль', async () => {
    const user = userEvent.setup()
    mockCatalogApi()
    renderApp('/ru/reset-password')
    await user.type(await screen.findByLabelText('Email'), USER.email)
    await user.click(screen.getByRole('button', { name: 'Отправить ссылку' }))
    expect(await screen.findByText(/письмо со ссылкой уже в пути/)).toBeInTheDocument()
  })

  it('новый пароль по ссылке — вход и профиль', async () => {
    const user = userEvent.setup()
    mockCatalogApi()
    const { router } = renderApp('/ru/reset-password?token=good-token')
    await user.type(await screen.findByLabelText('Новый пароль'), 'brand new password')
    await user.click(screen.getByRole('button', { name: 'Сохранить и войти' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/ru/profile'))
  })
})

describe('профиль', () => {
  it('гостю — предложение войти', async () => {
    mockCatalogApi()
    renderApp('/ru/profile')
    expect(await screen.findByText('Войдите, чтобы открыть профиль.')).toBeInTheDocument()
  })

  it('сохранение настроек и смена пароля', async () => {
    const user = userEvent.setup()
    const fetchMock = mockCatalogApi({ user: USER })
    renderApp('/ru/profile')
    const settings = within(await screen.findByRole('region', { name: 'Настройки' }))
    await user.selectOptions(settings.getByLabelText('Тема'), 'dark')
    await user.click(settings.getByRole('button', { name: 'Сохранить' }))
    expect(await settings.findByText('Сохранено.')).toBeInTheDocument()
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(calls(fetchMock, '/me').find((call) => call.method === 'PATCH')?.body).toMatchObject({
      theme: 'dark',
      locale: 'ru',
    })

    const password = within(screen.getByRole('region', { name: 'Пароль' }))
    await user.type(password.getByLabelText('Текущий пароль'), 'wrong one')
    await user.type(password.getByLabelText('Новый пароль'), 'new password!')
    await user.click(password.getByRole('button', { name: 'Сменить пароль' }))
    expect(await password.findByRole('alert')).toHaveTextContent('Текущий пароль указан неверно.')
  })

  it('выход', async () => {
    const user = userEvent.setup()
    mockCatalogApi({ user: USER })
    const { router } = renderApp('/ru/profile')
    localStorage.setItem(STORAGE_KEYS.bar, JSON.stringify(['lime']))
    await user.click(await screen.findByRole('button', { name: 'Выйти' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/ru'))
    expect(await screen.findByRole('link', { name: 'Войти' })).toBeInTheDocument()
    // Бар этого браузера уже в аккаунте — следующему гостю он не достаётся.
    expect(localStorage.getItem(STORAGE_KEYS.bar)).toBeNull()
  })

  it('после выхода 18+ из аккаунта не остаётся следующему', async () => {
    const user = userEvent.setup()
    mockCatalogApi({ user: { ...USER, age_confirmed: true } })
    const { router } = renderApp('/ru/profile')
    await waitFor(() => expect(localStorage.getItem(STORAGE_KEYS.ageGate)).toBe('account'))
    await user.click(await screen.findByRole('button', { name: 'Выйти' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/ru'))
    await waitFor(() => expect(localStorage.getItem(STORAGE_KEYS.ageGate)).toBeNull())
  })

  it('удаление аккаунта с подтверждением паролем', async () => {
    const user = userEvent.setup()
    mockCatalogApi({ user: USER })
    const { router } = renderApp('/ru/profile')
    const section = within(await screen.findByRole('region', { name: 'Удаление аккаунта' }))
    await user.type(section.getByLabelText('Введите пароль, чтобы подтвердить'), 'nope')
    await user.click(section.getByRole('button', { name: 'Удалить аккаунт навсегда' }))
    expect(await section.findByRole('alert')).toHaveTextContent('Подтверждение не совпало.')
    await user.clear(section.getByLabelText('Введите пароль, чтобы подтвердить'))
    await user.type(section.getByLabelText('Введите пароль, чтобы подтвердить'), PASSWORD)
    await user.click(section.getByRole('button', { name: 'Удалить аккаунт навсегда' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/ru'))
  })
})
