import { readStorage, STORAGE_KEYS } from '../lib/storage'

export const LANGUAGES = ['ru', 'uk', 'en'] as const
export type Language = (typeof LANGUAGES)[number]
export const DEFAULT_LANGUAGE: Language = 'ru'

export const LANGUAGE_NAMES: Record<Language, string> = {
  ru: 'Русский',
  uk: 'Українська',
  en: 'English',
}

/** Короткая подпись в переключателе: «UK» легко спутать с Великобританией. */
export const LANGUAGE_LABELS: Record<Language, string> = {
  ru: 'RU',
  uk: 'UA',
  en: 'EN',
}

export function isLanguage(value: string | undefined | null): value is Language {
  return LANGUAGES.includes(value as Language)
}

/** Сохранённый выбор, затем языки браузера, затем русский. */
export function detectLanguage(): Language {
  const stored = readStorage(STORAGE_KEYS.language)
  if (isLanguage(stored)) return stored
  const preferred = navigator.languages?.length ? navigator.languages : [navigator.language]
  for (const tag of preferred) {
    const base = tag?.toLowerCase().split('-')[0]
    if (isLanguage(base)) return base
  }
  return DEFAULT_LANGUAGE
}

/** Язык из первого сегмента пути: /uk/cocktails → uk. */
export function languageFromPath(pathname: string): Language | null {
  const first = pathname.split('/')[1]
  return isLanguage(first) ? first : null
}

/** Тот же путь на другом языке: /ru/about?x=1 → /en/about?x=1. */
export function switchLanguagePath(pathname: string, search: string, language: Language): string {
  const rest = languageFromPath(pathname) ? pathname.replace(/^\/[^/]+/, '') : pathname
  return `/${language}${rest === '/' ? '' : rest}${search}`
}
