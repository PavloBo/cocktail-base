import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'
import { localePath, useLanguage } from '../i18n/useLanguage'

/** Поиск ведёт в каталог с ?q=; сам каталог — этап 5. */
export function SearchBox({ size = 'small' }: { size?: 'small' | 'large' }) {
  const { t } = useTranslation()
  const language = useLanguage()
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const inputId = useId()

  const onSubmit = (event: React.FormEvent) => {
    event.preventDefault()
    const q = query.trim()
    const path = localePath(language, '/cocktails')
    void navigate(q ? `${path}?${new URLSearchParams({ q })}` : path)
  }

  const large = size === 'large'
  return (
    <form role="search" onSubmit={onSubmit} className="flex w-full gap-2">
      <label htmlFor={inputId} className="sr-only">
        {t('search.label')}
      </label>
      <input
        id={inputId}
        type="search"
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        placeholder={t('search.placeholder')}
        maxLength={100}
        className={`min-w-0 flex-1 rounded-full border border-input-border bg-surface px-4 placeholder:text-muted ${
          large ? 'py-3 text-lg' : 'py-1.5'
        }`}
      />
      {/* В шапке кнопки нет: форму отправляет Enter. */}
      {large && (
        <button type="submit" className="btn btn-primary">
          {t('search.submit')}
        </button>
      )}
    </form>
  )
}
