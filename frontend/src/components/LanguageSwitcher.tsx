import { useTranslation } from 'react-i18next'
import { Link, useLocation } from 'react-router'
import { LANGUAGE_LABELS, LANGUAGE_NAMES, LANGUAGES, switchLanguagePath } from '../i18n/languages'
import { useLanguage } from '../i18n/useLanguage'
import { STORAGE_KEYS, writeStorage } from '../lib/storage'

export function LanguageSwitcher() {
  const { t } = useTranslation()
  const current = useLanguage()
  const { pathname, search, hash } = useLocation()

  return (
    <nav
      aria-label={t('language.label')}
      className="flex rounded-full border border-border p-0.5 text-sm"
    >
      {LANGUAGES.map((language) => (
        <Link
          key={language}
          to={switchLanguagePath(pathname, search, language) + hash}
          hrefLang={language}
          lang={language}
          title={LANGUAGE_NAMES[language]}
          aria-current={language === current ? 'true' : undefined}
          onClick={() => writeStorage(STORAGE_KEYS.language, language)}
          className={`rounded-full px-2.5 py-1 ${
            language === current ? 'bg-accent text-on-accent' : 'text-muted hover:text-text'
          }`}
        >
          {/* Видимый код входит в доступное имя («RU Русский»): голосовое управление
              находит ссылку по тому, что написано на экране (WCAG 2.5.3). */}
          {LANGUAGE_LABELS[language]} <span className="sr-only">{LANGUAGE_NAMES[language]}</span>
        </Link>
      ))}
    </nav>
  )
}
