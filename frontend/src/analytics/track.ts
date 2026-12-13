// Своя статистика посещений (SPEC §4.10): события уходят через navigator.sendBeacon
// на /api/v1/events — без cookie-идентификаторов, без сторонних сервисов, не
// задерживая страницу. При «Do Not Track» / Global Privacy Control ничего не шлём
// (сервер такие запросы тоже не пишет).

import type { Language } from '../i18n/languages'

export type AnalyticsEvent =
  | {
      type: 'pageview'
      path: string
      referrer?: string
      utm_source?: string
      utm_medium?: string
      utm_campaign?: string
    }
  | { type: 'search'; query: string; results: number }
  | { type: 'filter'; filters: FilterName[] }
  | { type: 'bar_add'; ingredient: string }
  | { type: 'match'; ingredients: number; found: number }
  | { type: 'age_gate'; action: 'shown' | 'confirmed' | 'declined' }
// Регистрации и входы пишет сервер: от браузера он их не принимает.

export type FilterName =
  'q' | 'alcoholic' | 'strength' | 'tag' | 'glass' | 'method' | 'difficulty' | 'ingredient' | 'sort'

const ENDPOINT = '/api/v1/events'

function optedOut(): boolean {
  const nav = navigator as Navigator & { globalPrivacyControl?: boolean }
  return nav.doNotTrack === '1' || nav.globalPrivacyControl === true
}

function currentLanguage(): Language | undefined {
  const lang = document.documentElement.lang
  return lang === 'ru' || lang === 'uk' || lang === 'en' ? lang : undefined
}

let paused = false

/**
 * Не слать события (вошёл администратор). Сервер админов тоже не пишет, но узнаёт
 * их по access-cookie, которая живёт 15 минут, — после перерыва их отсекает фронтенд.
 */
export function pauseTracking(value: boolean): void {
  paused = value
}

/** Отправить событие. Ошибки и отказ браузера молча игнорируются: статистика не важнее страницы. */
export function track(event: AnalyticsEvent): void {
  if (paused || typeof navigator.sendBeacon !== 'function' || optedOut()) return
  const body = JSON.stringify({ ...event, locale: currentLanguage() })
  try {
    navigator.sendBeacon(ENDPOINT, new Blob([body], { type: 'application/json' }))
  } catch {
    // Квота beacon исчерпана или запрос заблокирован — не страшно.
  }
}
