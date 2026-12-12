import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'
import en from '../locales/en/common.json'
import ru from '../locales/ru/common.json'
import uk from '../locales/uk/common.json'
import { DEFAULT_LANGUAGE, type Language } from './languages'

export const resources = {
  ru: { common: ru },
  uk: { common: uk },
  en: { common: en },
} as const

declare module 'i18next' {
  interface CustomTypeOptions {
    defaultNS: 'common'
    resources: (typeof resources)['ru']
  }
}

export function initI18n(language: Language = DEFAULT_LANGUAGE) {
  if (i18n.isInitialized) {
    void i18n.changeLanguage(language)
    return i18n
  }
  void i18n.use(initReactI18next).init({
    resources,
    lng: language,
    fallbackLng: DEFAULT_LANGUAGE,
    defaultNS: 'common',
    interpolation: { escapeValue: false }, // React сам экранирует
    initAsync: false,
  })
  return i18n
}

export default i18n
