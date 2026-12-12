import { useTranslation } from 'react-i18next'
import { DEFAULT_LANGUAGE, isLanguage, type Language } from './languages'

/** Текущий язык интерфейса (совпадает с префиксом URL). */
export function useLanguage(): Language {
  const { i18n } = useTranslation()
  return isLanguage(i18n.language) ? i18n.language : DEFAULT_LANGUAGE
}

/** Ссылка внутри сайта с языковым префиксом: localePath('ru', '/about') → /ru/about. */
export function localePath(language: Language, path = ''): string {
  return `/${language}${path}`
}
