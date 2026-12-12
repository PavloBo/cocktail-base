import { readStorage, STORAGE_KEYS, writeStorage } from '../lib/storage'

export const THEME_PREFERENCES = ['auto', 'light', 'dark'] as const
export type ThemePreference = (typeof THEME_PREFERENCES)[number]

export function readThemePreference(): ThemePreference {
  const stored = readStorage(STORAGE_KEYS.theme)
  return THEME_PREFERENCES.includes(stored as ThemePreference)
    ? (stored as ThemePreference)
    : 'auto'
}

/**
 * «auto» — атрибута нет, тему выбирает CSS по prefers-color-scheme.
 * Тот же код в упрощённом виде выполняется в index.html до отрисовки, чтобы не мигало.
 */
export function applyThemePreference(preference: ThemePreference): void {
  const root = document.documentElement
  if (preference === 'auto') delete root.dataset.theme
  else root.dataset.theme = preference
}

export function saveThemePreference(preference: ThemePreference): void {
  writeStorage(STORAGE_KEYS.theme, preference === 'auto' ? null : preference)
  applyThemePreference(preference)
}

export function nextThemePreference(current: ThemePreference): ThemePreference {
  return THEME_PREFERENCES[(THEME_PREFERENCES.indexOf(current) + 1) % THEME_PREFERENCES.length]
}
