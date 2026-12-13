// localStorage может быть недоступен (приватный режим, запрет cookie) — тогда
// настройки просто не сохраняются между визитами.
export function readStorage(key: string): string | null {
  try {
    return window.localStorage.getItem(key)
  } catch {
    return null
  }
}

export function writeStorage(key: string, value: string | null): void {
  try {
    if (value === null) window.localStorage.removeItem(key)
    else window.localStorage.setItem(key, value)
  } catch {
    // ignore
  }
}

export const STORAGE_KEYS = {
  language: 'drink.language',
  theme: 'drink.theme',
  ageGate: 'drink.ageGate',
  units: 'drink.units',
  bar: 'drink.bar',
  /** Что из гостевого бара уже перенесено в аккаунт: {user, slugs}. */
  barMerged: 'drink.barMerged',
} as const
