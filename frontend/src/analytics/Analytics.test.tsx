import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AgeGated } from '../age-gate/AgeGated'
import { AgeGateProvider } from '../age-gate/AgeGateProvider'
import { mockCatalogApi, renderApp } from '../test/render'
import { STORAGE_KEYS } from '../lib/storage'
import { pauseTracking, track } from './track'

type Sent = Record<string, unknown>
let sent: Promise<Sent>[] = []

function stubBeacon() {
  const beacon = vi.fn((url: string, body: Blob) => {
    expect(url).toBe('/api/v1/events')
    sent.push(body.text().then((text) => JSON.parse(text) as Sent))
    return true
  })
  Object.defineProperty(navigator, 'sendBeacon', { value: beacon, configurable: true })
  return beacon
}

async function events(): Promise<Sent[]> {
  return Promise.all(sent)
}

async function ofType(type: string): Promise<Sent[]> {
  return (await events()).filter((event) => event.type === type)
}

beforeEach(() => {
  sent = []
  stubBeacon()
})

afterEach(() => {
  Reflect.deleteProperty(navigator, 'sendBeacon')
  Reflect.deleteProperty(navigator, 'doNotTrack')
  Reflect.deleteProperty(navigator, 'globalPrivacyControl')
})

describe('статистика', () => {
  it('событие уходит beacon-ом с языком страницы', async () => {
    document.documentElement.lang = 'uk'
    track({ type: 'bar_add', ingredient: 'lime' })
    expect(await events()).toEqual([{ type: 'bar_add', ingredient: 'lime', locale: 'uk' }])
  })

  it('при Do Not Track и Global Privacy Control ничего не уходит', async () => {
    Object.defineProperty(navigator, 'doNotTrack', { value: '1', configurable: true })
    track({ type: 'bar_add', ingredient: 'lime' })
    Reflect.deleteProperty(navigator, 'doNotTrack')
    Object.defineProperty(navigator, 'globalPrivacyControl', { value: true, configurable: true })
    track({ type: 'bar_add', ingredient: 'lime' })
    expect(await events()).toEqual([])
  })

  it('без sendBeacon молча ничего не делает', () => {
    Reflect.deleteProperty(navigator, 'sendBeacon')
    expect(() => track({ type: 'bar_add', ingredient: 'lime' })).not.toThrow()
  })

  it('просмотр на каждую смену пути; UTM — только у первого; админка не считается', async () => {
    const user = userEvent.setup()
    mockCatalogApi()
    const { router } = renderApp('/ru/about?utm_source=mail&utm_campaign=winter&x=1')
    await waitFor(async () => expect(await ofType('pageview')).toHaveLength(1))
    await router.navigate('/ru/cocktails?tag=sour')
    await router.navigate('/ru/cocktails?tag=classic') // тот же путь — не новый просмотр
    await router.navigate('/ru/admin')
    await user.click(await screen.findByRole('link', { name: 'Drink' }))
    await waitFor(async () => expect(await ofType('pageview')).toHaveLength(3))
    const views = await ofType('pageview')
    expect(views[0]).toEqual({
      type: 'pageview',
      path: '/ru/about',
      utm_source: 'mail',
      utm_campaign: 'winter',
      locale: 'ru',
    })
    expect(views.map((view) => view.path)).toEqual(['/ru/about', '/ru/cocktails', '/ru'])
    expect(views[1]).not.toHaveProperty('utm_source')
  })

  it('поиск в каталоге — запрос и число результатов; фильтры — только названия', async () => {
    const user = userEvent.setup()
    mockCatalogApi()
    const { router } = renderApp('/ru/cocktails')
    await user.click(await screen.findByRole('checkbox', { name: 'Кислый' }))
    await waitFor(async () =>
      expect(await ofType('filter')).toEqual([{ type: 'filter', filters: ['tag'], locale: 'ru' }]),
    )
    // Недонабранный запрос сменился раньше, чем посетитель остановился, — не считается.
    await router.navigate('/ru/cocktails?tag=sour&q=moj')
    await router.navigate('/ru/cocktails?tag=sour&q=mojito')
    await waitFor(async () => expect(await ofType('search')).toHaveLength(1), { timeout: 4000 })
    const [search] = await ofType('search')
    expect(search).toMatchObject({ type: 'search', query: 'mojito' })
    expect(typeof search.results).toBe('number')
    // Переход на другую страницу результатов — не новый поиск и не новый фильтр.
    await router.navigate('/ru/cocktails?tag=sour&q=mojito&page=2')
    expect(await ofType('search')).toHaveLength(1)
    expect(await ofType('filter')).toHaveLength(1)
  })

  it('пока вошёл администратор, события не уходят', async () => {
    pauseTracking(true)
    track({ type: 'bar_add', ingredient: 'lime' })
    pauseTracking(false)
    track({ type: 'bar_add', ingredient: 'mint' })
    expect((await events()).map((event) => event.ingredient)).toEqual(['mint'])
  })

  it('бар: добавление — событие, удаление — нет; подбор — один раз на состав', async () => {
    const user = userEvent.setup()
    mockCatalogApi()
    localStorage.removeItem(STORAGE_KEYS.bar)
    renderApp('/ru/bar')
    await user.click(await screen.findByRole('button', { name: 'Лайм', pressed: false }))
    await user.click(await screen.findByRole('button', { name: 'Лайм', pressed: true }))
    await user.click(await screen.findByRole('button', { name: 'Лайм', pressed: false }))
    expect((await ofType('bar_add')).map((event) => event.ingredient)).toEqual(['lime', 'lime'])
    await waitFor(async () => expect(await ofType('match')).toHaveLength(1))
    // Тот же состав (лайм убрали и вернули) — подбор уже посчитан.
    expect((await ofType('match'))[0]).toMatchObject({ type: 'match', ingredients: 1 })
  })

  it('воронка гейта 18+: показ и ответ', async () => {
    const user = userEvent.setup()
    render(
      <AgeGateProvider>
        <AgeGated isAlcoholic>
          <p>Рецепт</p>
        </AgeGated>
      </AgeGateProvider>,
    )
    await user.click(screen.getByRole('button', { name: 'Да, мне есть 18' }))
    expect((await ofType('age_gate')).map((event) => event.action)).toEqual(['shown', 'confirmed'])
  })
})
