import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'
import { useSearch } from '../api/catalog'
import { localePath, useLanguage } from '../i18n/useLanguage'
import { cocktailImage, ingredientImage } from '../lib/images'
import { useDebounced } from '../lib/useDebounced'
import { FallbackMark } from './Badges'
import { Picture } from './Picture'

interface Option {
  id: string
  label: string
  isFallback: boolean
  image: string | null
  href: string
  group: 'cocktails' | 'ingredients' | 'all'
}

/**
 * Поиск с подсказками (шаблон ARIA combobox): стрелки выбирают подсказку, Enter
 * открывает её, а без выбора — каталог с ?q=. Esc закрывает список.
 */
export function SearchBox({ size = 'small' }: { size?: 'small' | 'large' }) {
  const { t } = useTranslation()
  const language = useLanguage()
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)
  const id = useId()
  const listId = `${id}-list`
  const debounced = useDebounced(query, 250)
  const search = useSearch(debounced)

  const q = query.trim()
  const catalogHref = `${localePath(language, '/cocktails')}${q ? `?${new URLSearchParams({ q })}` : ''}`
  const options: Option[] = []
  if (search.data && q.length >= 2) {
    for (const c of search.data.cocktails) {
      options.push({
        id: `${id}-c-${c.slug}`,
        label: c.name,
        isFallback: c.is_fallback,
        image: cocktailImage(c.image_url, 'medium'),
        href: localePath(language, `/cocktails/${c.slug}`),
        group: 'cocktails',
      })
    }
    for (const i of search.data.ingredients) {
      options.push({
        id: `${id}-i-${i.slug}`,
        label: i.name,
        isFallback: i.is_fallback,
        image: ingredientImage(i.image_url, 'small'),
        href: localePath(language, `/ingredients/${i.slug}`),
        group: 'ingredients',
      })
    }
    options.push({
      id: `${id}-all`,
      label: t('search.showAll', { q }),
      isFallback: false,
      image: null,
      href: catalogHref,
      group: 'all',
    })
  }
  const expanded = open && options.length > 0

  const go = (href: string) => {
    setOpen(false)
    setActive(-1)
    setQuery('')
    void navigate(href)
  }

  const onKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      if (!options.length) return
      event.preventDefault()
      setOpen(true)
      const step = event.key === 'ArrowDown' ? 1 : -1
      // Позиции: -1 — само поле, 0…n-1 — подсказки; по кругу.
      setActive((index) => {
        const next = index + step
        if (next >= options.length) return -1
        if (next < -1) return options.length - 1
        return next
      })
    } else if (event.key === 'Escape') {
      if (expanded) {
        event.preventDefault()
        setOpen(false)
        setActive(-1)
      }
    }
  }

  const onSubmit = (event: React.FormEvent) => {
    event.preventDefault()
    go(expanded && active >= 0 && active < options.length ? options[active].href : catalogHref)
  }

  const large = size === 'large'
  const groups: { key: Option['group']; title?: string }[] = [
    { key: 'cocktails', title: t('search.cocktailsGroup') },
    { key: 'ingredients', title: t('search.ingredientsGroup') },
    { key: 'all' },
  ]

  return (
    <form role="search" onSubmit={onSubmit} className="relative flex w-full gap-2">
      <label htmlFor={`${id}-input`} className="sr-only">
        {t('search.label')}
      </label>
      <input
        id={`${id}-input`}
        type="search"
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={expanded}
        aria-controls={listId}
        aria-activedescendant={
          expanded && active >= 0 && active < options.length ? options[active].id : undefined
        }
        autoComplete="off"
        value={query}
        onChange={(event) => {
          setQuery(event.target.value)
          setOpen(true)
          setActive(-1)
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={onKeyDown}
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
      <div
        id={listId}
        role="listbox"
        aria-label={t('search.label')}
        hidden={!expanded}
        className="absolute top-full right-0 z-40 mt-2 max-h-[70vh] w-full min-w-72 max-w-[calc(100vw-2rem)] overflow-auto rounded-2xl border border-border bg-surface p-2 shadow-xl"
      >
        {search.data && options.length === 1 && (
          <p className="px-3 py-2 text-sm text-muted">{t('search.noResults')}</p>
        )}
        {groups.map(({ key, title }) => {
          const items = options.filter((option) => option.group === key)
          if (!items.length) return null
          return (
            <div key={key} role="group" aria-label={title}>
              {title && (
                <p className="px-3 pt-2 pb-1 text-xs font-semibold text-muted uppercase">{title}</p>
              )}
              {items.map((option) => {
                const index = options.indexOf(option)
                return (
                  <div
                    key={option.id}
                    id={option.id}
                    role="option"
                    aria-selected={index === active}
                    // mousedown, а не click: иначе input теряет фокус и список закрывается раньше.
                    onMouseDown={(event) => {
                      event.preventDefault()
                      go(option.href)
                    }}
                    onMouseEnter={() => setActive(index)}
                    className={`flex cursor-pointer items-center gap-3 rounded-xl px-3 py-1.5 ${
                      index === active ? 'bg-border/50' : ''
                    } ${key === 'all' ? 'mt-1 text-accent' : ''}`}
                  >
                    {key !== 'all' && (
                      <Picture
                        src={option.image}
                        alt=""
                        fit={key === 'ingredients' ? 'contain' : 'cover'}
                        className="size-8 shrink-0 rounded-lg"
                      />
                    )}
                    <span>
                      {option.label}
                      <FallbackMark show={option.isFallback} />
                    </span>
                  </div>
                )
              })}
            </div>
          )
        })}
      </div>
    </form>
  )
}
