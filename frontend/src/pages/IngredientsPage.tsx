import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'
import { useCategories, useIngredients } from '../api/catalog'
import type { IngredientSummary } from '../api/types'
import { AlcoholHiddenNotice } from '../components/AlcoholHiddenNotice'
import { AlcoholBadge, FallbackMark } from '../components/Badges'
import { Pagination } from '../components/Pagination'
import { PageOutOfRange } from '../components/PageOutOfRange'
import { isOutOfRange } from '../lib/pagination'
import { Picture } from '../components/Picture'
import { Loading, LoadError } from '../components/QueryState'
import { localePath, useLanguage } from '../i18n/useLanguage'
import { ingredientImage } from '../lib/images'
import { useDocumentTitle } from '../lib/useDocumentTitle'

const PAGE_SIZE = 48
const SLUG = /^[a-z0-9]+(?:-[a-z0-9]+)*$/

export function IngredientsPage() {
  const { t } = useTranslation()
  useDocumentTitle(t('ingredients.title'))
  const [params, setParams] = useSearchParams()
  const rawCategory = params.get('category')
  const category = rawCategory && SLUG.test(rawCategory) ? rawCategory : null
  const rawPage = Number(params.get('page'))
  const page = Number.isInteger(rawPage) && rawPage > 1 ? rawPage : 1
  const categories = useCategories()
  const ingredients = useIngredients({
    category: category ? [category] : undefined,
    page,
    page_size: PAGE_SIZE,
  })

  const go = (next: { category?: string | null; page?: number }) => {
    const search = new URLSearchParams()
    const nextCategory = next.category !== undefined ? next.category : category
    if (nextCategory) search.set('category', nextCategory)
    if (next.page && next.page > 1) search.set('page', String(next.page))
    setParams(search)
  }

  const chip = (active: boolean) =>
    `rounded-full border px-3 py-1 text-sm ${active ? 'border-accent bg-accent text-on-accent' : 'border-border hover:border-muted'}`

  return (
    <div>
      <h1 className="text-3xl font-semibold tracking-tight">{t('ingredients.title')}</h1>
      <div className="mt-2">
        <AlcoholHiddenNotice />
      </div>
      <nav aria-label={t('ingredients.categories')} className="mt-6">
        <ul className="flex flex-wrap gap-2">
          <li>
            <button
              type="button"
              aria-pressed={!category}
              className={chip(!category)}
              onClick={() => go({ category: null })}
            >
              {t('ingredients.allCategories')}
            </button>
          </li>
          {(categories.data ?? []).map((item) => (
            <li key={item.slug}>
              <button
                type="button"
                aria-pressed={category === item.slug}
                className={chip(category === item.slug)}
                onClick={() => go({ category: item.slug })}
              >
                {item.name}
              </button>
            </li>
          ))}
        </ul>
      </nav>

      <div className="mt-6">
        {ingredients.isPending ? (
          <Loading />
        ) : ingredients.isError ? (
          <LoadError onRetry={() => void ingredients.refetch()} />
        ) : isOutOfRange(ingredients.data, page) ? (
          <PageOutOfRange onFirst={() => go({ page: 1 })} />
        ) : (
          <div className={ingredients.isPlaceholderData ? 'opacity-60' : ''}>
            <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6">
              {ingredients.data.items.map((item) => (
                <li key={item.slug}>
                  <IngredientCard ingredient={item} />
                </li>
              ))}
            </ul>
            <Pagination
              page={page}
              pageCount={Math.ceil(ingredients.data.total / PAGE_SIZE)}
              onChange={(next) => {
                go({ page: next })
                window.scrollTo({ top: 0 })
              }}
            />
          </div>
        )}
      </div>
    </div>
  )
}

function IngredientCard({ ingredient }: { ingredient: IngredientSummary }) {
  const { t } = useTranslation()
  const language = useLanguage()
  return (
    <article className="group relative flex h-full flex-col items-center gap-2 rounded-2xl border border-border bg-surface p-3 text-center hover:shadow-md">
      {ingredient.is_alcoholic && (
        <div className="absolute top-2 right-2">
          <AlcoholBadge />
        </div>
      )}
      <Picture
        src={ingredientImage(ingredient.image_url, 'small')}
        alt=""
        fit="contain"
        className="size-20"
      />
      <h2 className="text-sm font-medium leading-snug">
        <Link
          to={localePath(language, `/ingredients/${ingredient.slug}`)}
          className="after:absolute after:inset-0 group-hover:text-accent"
        >
          {ingredient.name}
        </Link>
        <FallbackMark show={ingredient.is_fallback} />
      </h2>
      <p className="text-xs text-muted">
        {t('ingredient.cocktailCount', { count: ingredient.cocktail_count })}
      </p>
    </article>
  )
}
