import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useCategories, useIngredients } from '../api/catalog'
import type { IngredientSummary } from '../api/types'
import { AlcoholHiddenNotice } from '../components/AlcoholHiddenNotice'
import { FallbackMark } from '../components/Badges'
import { Pagination } from '../components/Pagination'
import { Picture } from '../components/Picture'
import { Loading, LoadError } from '../components/QueryState'
import { ingredientImage } from '../lib/images'
import { useDebounced } from '../lib/useDebounced'
import { MAX_BAR_SIZE } from './barStore'
import { useBar } from './useBar'

const PAGE_SIZE = 36

/** Выбор ингредиентов: поиск, категории, плитки-переключатели. Базовые не показываем. */
export function IngredientPicker() {
  const { t } = useTranslation()
  const bar = useBar()
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState<string | null>(null)
  const [page, setPage] = useState(1)
  const q = useDebounced(query.trim(), 250)
  const categories = useCategories()
  const ingredients = useIngredients({
    basic: false,
    q: q.length >= 2 ? q : undefined,
    category: category ? [category] : undefined,
    page,
    page_size: PAGE_SIZE,
  })

  const chip = (active: boolean) =>
    `rounded-full border px-3 py-1 text-sm ${active ? 'border-accent bg-accent text-on-accent' : 'border-border hover:border-muted'}`

  return (
    <section aria-labelledby="bar-picker" className="flex flex-col gap-4">
      <h2 id="bar-picker" className="text-xl font-semibold">
        {t('bar.add')}
      </h2>
      <AlcoholHiddenNotice />
      <div className="flex flex-col gap-1">
        <label htmlFor="bar-search" className="text-sm text-muted">
          {t('bar.searchLabel')}
        </label>
        <input
          id="bar-search"
          type="search"
          value={query}
          maxLength={100}
          onChange={(event) => {
            setQuery(event.target.value)
            setPage(1)
          }}
          placeholder={t('bar.searchPlaceholder')}
          className="rounded-full border border-input-border bg-surface px-4 py-2"
        />
      </div>
      <div role="group" aria-label={t('ingredients.categories')} className="flex flex-wrap gap-2">
        <button
          type="button"
          aria-pressed={category === null}
          className={chip(category === null)}
          onClick={() => {
            setCategory(null)
            setPage(1)
          }}
        >
          {t('ingredients.allCategories')}
        </button>
        {(categories.data ?? [])
          .filter((item) => item.slug !== 'basics') // базовые и так всегда есть
          .map((item) => (
            <button
              key={item.slug}
              type="button"
              aria-pressed={category === item.slug}
              className={chip(category === item.slug)}
              onClick={() => {
                setCategory(item.slug)
                setPage(1)
              }}
            >
              {item.name}
            </button>
          ))}
      </div>
      {bar.isFull && (
        <p role="status" className="text-sm text-muted">
          {t('bar.full', { max: MAX_BAR_SIZE })}
        </p>
      )}

      {ingredients.isPending ? (
        <Loading />
      ) : ingredients.isError ? (
        <LoadError onRetry={() => void ingredients.refetch()} />
      ) : ingredients.data.items.length === 0 ? (
        <p className="py-6 text-center text-muted">{t('bar.noIngredients')}</p>
      ) : (
        <div className={ingredients.isPlaceholderData ? 'opacity-60' : ''}>
          <ul className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-2">
            {ingredients.data.items.map((item) => (
              <li key={item.slug}>
                <IngredientToggle ingredient={item} />
              </li>
            ))}
          </ul>
          <Pagination
            page={page}
            pageCount={Math.ceil(ingredients.data.total / PAGE_SIZE)}
            onChange={setPage}
          />
        </div>
      )}
    </section>
  )
}

function IngredientToggle({ ingredient }: { ingredient: IngredientSummary }) {
  const bar = useBar()
  const selected = bar.has(ingredient.slug)
  return (
    <button
      type="button"
      aria-pressed={selected}
      disabled={!selected && bar.isFull}
      onClick={() => bar.toggle(ingredient.slug)}
      className={`flex w-full items-center gap-2 rounded-xl border p-2 text-left text-sm disabled:opacity-50 ${
        selected ? 'border-accent bg-accent/10' : 'border-border hover:border-muted'
      }`}
    >
      <Picture
        src={ingredientImage(ingredient.image_url, 'small')}
        alt=""
        fit="contain"
        className="size-9 shrink-0"
      />
      <span className="min-w-0 flex-1 leading-snug">
        {ingredient.name}
        <FallbackMark show={ingredient.is_fallback} />
      </span>
      <span
        aria-hidden="true"
        className={`flex size-5 shrink-0 items-center justify-center rounded-full border ${
          selected ? 'border-accent bg-accent text-on-accent' : 'border-input-border'
        }`}
      >
        {selected && (
          <svg viewBox="0 0 20 20" className="size-3.5">
            <path d="M4 10.5l4 4 8-9" stroke="currentColor" strokeWidth="2.2" fill="none" />
          </svg>
        )}
      </span>
    </button>
  )
}
