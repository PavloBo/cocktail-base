import { useId } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'
import { useIngredient } from '../api/catalog'
import type { IngredientDetail } from '../api/types'
import { BarWriteError } from '../bar/BarWriteError'
import { useBar } from '../bar/useBar'
import { AlcoholBadge, FallbackMark } from '../components/Badges'
import { CocktailGrid } from '../components/CocktailCard'
import { DetailState } from '../components/DetailState'
import { Picture } from '../components/Picture'
import { localePath, useLanguage } from '../i18n/useLanguage'
import { ingredientImage } from '../lib/images'
import { useDocumentTitle } from '../lib/useDocumentTitle'

export function IngredientPage() {
  const { slug = '' } = useParams()
  const ingredient = useIngredient(slug)
  useDocumentTitle(ingredient.data?.name)
  return (
    <DetailState
      isPending={ingredient.isPending}
      hasData={ingredient.data !== undefined}
      error={ingredient.error}
      onRetry={() => void ingredient.refetch()}
    >
      {() => <IngredientView ingredient={ingredient.data!} />}
    </DetailState>
  )
}

function IngredientView({ ingredient }: { ingredient: IngredientDetail }) {
  const { t } = useTranslation()
  const language = useLanguage()
  const ids = { substitutes: useId(), cocktails: useId() }
  const allCocktails = `${localePath(language, '/cocktails')}?ingredient=${ingredient.slug}`

  return (
    <article className="flex flex-col gap-10">
      <div className="grid gap-8 sm:grid-cols-[12rem_1fr]">
        <Picture
          src={ingredientImage(ingredient.image_url, 'medium')}
          alt={ingredient.name}
          fit="contain"
          className="aspect-square w-48 rounded-2xl bg-surface"
        />
        <div className="flex flex-col gap-4">
          <header>
            <h1 className="flex flex-wrap items-center gap-3 text-3xl font-semibold tracking-tight sm:text-4xl">
              <span>
                {ingredient.name}
                <FallbackMark show={ingredient.is_fallback} />
              </span>
              {ingredient.is_alcoholic && <AlcoholBadge />}
            </h1>
            <dl className="mt-3 flex flex-wrap gap-x-8 gap-y-2">
              {ingredient.category && (
                <div>
                  <dt className="text-sm text-muted">{t('ingredient.category')}</dt>
                  <dd>
                    <Link
                      to={`${localePath(language, '/ingredients')}?category=${ingredient.category.slug}`}
                      className="link"
                    >
                      {ingredient.category.name}
                    </Link>
                  </dd>
                </div>
              )}
              {ingredient.abv !== null && (
                <div>
                  <dt className="text-sm text-muted">{t('ingredient.abv')}</dt>
                  <dd className="font-medium">
                    {t('ingredient.abvValue', { value: ingredient.abv })}
                  </dd>
                </div>
              )}
            </dl>
            {ingredient.is_basic ? (
              <p className="mt-3 text-sm text-muted">{t('ingredient.basic')}</p>
            ) : (
              <BarToggle slug={ingredient.slug} />
            )}
          </header>
          {ingredient.content_is_fallback && (
            <p className="rounded-xl border border-border bg-surface px-4 py-2 text-sm text-muted">
              {t('common.contentFallback')}
            </p>
          )}
          {ingredient.description && (
            <p className="max-w-prose whitespace-pre-line">{ingredient.description}</p>
          )}
          {ingredient.substitutes.length > 0 && (
            <section aria-labelledby={ids.substitutes}>
              <h2 id={ids.substitutes} className="text-lg font-semibold">
                {t('ingredient.substitutes')}
              </h2>
              <ul className="mt-2 flex flex-col gap-1">
                {ingredient.substitutes.map((substitute) => (
                  <li key={substitute.slug}>
                    <Link
                      to={localePath(language, `/ingredients/${substitute.slug}`)}
                      className="link"
                    >
                      {substitute.name}
                    </Link>
                    {substitute.note && <span className="text-muted"> — {substitute.note}</span>}
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      </div>

      <section aria-labelledby={ids.cocktails}>
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <h2 id={ids.cocktails} className="text-xl font-semibold">
            {t('ingredient.cocktails')}
          </h2>
          {/* Число — публичные коктейли (их и покажет каталог); у своего ингредиента
              только свои рецепты, каталог их не знает. */}
          {!ingredient.is_private &&
            ingredient.cocktail_count >
              ingredient.cocktails.filter((cocktail) => !cocktail.is_private).length && (
              <Link to={allCocktails} className="link">
                {t('ingredient.allCocktails', { count: ingredient.cocktail_count })}
              </Link>
            )}
        </div>
        <div className="mt-4">
          {ingredient.cocktails.length > 0 ? (
            <CocktailGrid cocktails={ingredient.cocktails} />
          ) : (
            <p className="text-muted">{t('ingredient.noCocktails')}</p>
          )}
        </div>
      </section>
    </article>
  )
}

function BarToggle({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const bar = useBar()
  const inBar = bar.has(slug)
  // Одна кнопка-переключатель: элемент остаётся на месте, фокус не теряется.
  return (
    <div className="mt-4 flex flex-wrap items-center gap-3">
      <button
        type="button"
        aria-pressed={inBar}
        className={`btn gap-1.5 ${inBar ? 'btn-secondary' : 'btn-primary'}`}
        disabled={!inBar && bar.isFull}
        onClick={() => bar.toggle(slug)}
      >
        {inBar && (
          <svg viewBox="0 0 20 20" className="size-4 text-success" aria-hidden="true">
            <path d="M4 10.5l4 4 8-9" stroke="currentColor" strokeWidth="2.2" fill="none" />
          </svg>
        )}
        {inBar ? t('ingredient.inBar') : t('ingredient.addToBar')}
      </button>
      {inBar && <span className="text-sm text-muted">{t('ingredient.removeHint')}</span>}
      <div className="w-full empty:hidden">
        <BarWriteError />
      </div>
    </div>
  )
}
