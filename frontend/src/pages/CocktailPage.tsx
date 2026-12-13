import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'
import { useCocktail } from '../api/catalog'
import type { CocktailDetail, RecipeLine } from '../api/types'
import { useBar } from '../bar/useBar'
import { FallbackMark } from '../components/Badges'
import { DetailState } from '../components/DetailState'
import { Picture } from '../components/Picture'
import { localePath, useLanguage } from '../i18n/useLanguage'
import { cocktailImage } from '../lib/images'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import {
  clampServings,
  displayAmount,
  MAX_SERVINGS,
  MIN_SERVINGS,
  type UnitSystem,
} from '../lib/units'
import { useUnitSystem } from '../lib/useUnitSystem'
import { useCocktailPersonal } from '../personal/api'
import { FavoriteButton, RatingSection, ShoppingButton } from '../personal/CocktailActions'

/** Без количества «по вкусу» звучит странно: лёд просто кладут. */
const NO_AMOUNT_HINT = new Set(['ice', 'crushed-ice', 'ice-cubes'])

export function CocktailPage() {
  const { slug = '' } = useParams()
  const cocktail = useCocktail(slug)
  useDocumentTitle(cocktail.data?.name)
  return (
    <DetailState
      isPending={cocktail.isPending}
      hasData={cocktail.data !== undefined}
      error={cocktail.error}
      onRetry={() => void cocktail.refetch()}
    >
      {/* key: при переходе на другой коктейль порции начинаются заново. */}
      {() => <CocktailView key={cocktail.data!.slug} cocktail={cocktail.data!} />}
    </DetailState>
  )
}

function CocktailView({ cocktail }: { cocktail: CocktailDetail }) {
  const { t } = useTranslation()
  const language = useLanguage()
  const [servings, setServings] = useState(1)
  const [system, setSystem] = useUnitSystem()
  // Что из этого коктейля уже в списке покупок (только у вошедшего).
  const shopping = useCocktailPersonal(cocktail.slug).data?.shopping
  const ids = {
    servings: useId(),
    units: useId(),
    ingredients: useId(),
    steps: useId(),
    description: useId(),
  }

  const facts = [
    cocktail.glass && [t('cocktail.glass'), cocktail.glass.name],
    cocktail.method && [t('cocktail.method'), cocktail.method.name],
    cocktail.abv_estimate !== null &&
      cocktail.is_alcoholic && [
        t('cocktail.abv'),
        t('cocktail.abvValue', { value: Math.round(cocktail.abv_estimate) }),
      ],
    cocktail.difficulty && [
      t('cocktail.difficulty'),
      t(`difficulty.${cocktail.difficulty}` as 'difficulty.1'),
    ],
  ].filter(Boolean) as [string, string][]

  return (
    <article className="grid gap-8 md:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
      <div>
        <Picture
          src={cocktailImage(cocktail.image_url, 'full')}
          alt={cocktail.name}
          className="aspect-square max-h-72 w-full rounded-2xl md:max-h-none"
        />
      </div>

      <div className="flex flex-col gap-8">
        <header>
          <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">
            {cocktail.name}
            <FallbackMark show={cocktail.is_fallback} />
          </h1>
          {cocktail.tags.length > 0 && (
            <ul className="mt-3 flex flex-wrap gap-2">
              {cocktail.tags.map((tag) => (
                <li key={tag.slug}>
                  <Link
                    to={`${localePath(language, '/cocktails')}?tag=${tag.slug}`}
                    className="rounded-full border border-border px-3 py-0.5 text-sm text-muted hover:text-text"
                  >
                    {tag.name}
                  </Link>
                </li>
              ))}
            </ul>
          )}
          {cocktail.recipe_id && (
            <p className="mt-3 flex flex-wrap items-center gap-3 text-sm">
              <span className="rounded-full border border-accent/50 px-3 py-0.5 text-accent">
                {t('recipes.mine')}
              </span>
              <Link
                to={localePath(language, `/my-recipes/${cocktail.recipe_id}/edit`)}
                className="link"
              >
                {t('recipes.editRecipe')}
              </Link>
            </p>
          )}
          <div className="mt-4 empty:hidden">
            <FavoriteButton slug={cocktail.slug} />
          </div>
          {facts.length > 0 && (
            <dl className="mt-4 grid grid-cols-2 gap-x-6 gap-y-2 sm:grid-cols-4">
              {facts.map(([label, value]) => (
                <div key={label}>
                  <dt className="text-sm text-muted">{label}</dt>
                  <dd className="font-medium">{value}</dd>
                </div>
              ))}
            </dl>
          )}
        </header>

        {cocktail.content_is_fallback && (
          <p className="rounded-xl border border-border bg-surface px-4 py-2 text-sm text-muted">
            {t('common.contentFallback')}
          </p>
        )}

        <section aria-labelledby={ids.ingredients}>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 id={ids.ingredients} className="text-xl font-semibold">
              {t('cocktail.ingredients')}
            </h2>
            <div className="flex flex-wrap items-center gap-4 text-sm">
              <div className="flex items-center gap-2" role="group" aria-labelledby={ids.servings}>
                <span id={ids.servings} className="text-muted">
                  {t('cocktail.servings')}
                </span>
                <button
                  type="button"
                  aria-label={t('cocktail.servingsLess')}
                  disabled={servings <= MIN_SERVINGS}
                  onClick={() => setServings((n) => clampServings(n - 1))}
                  className="size-8 rounded-full border border-input-border disabled:opacity-40"
                >
                  −
                </button>
                <output aria-live="polite" className="min-w-6 text-center font-medium">
                  {servings}
                </output>
                <button
                  type="button"
                  aria-label={t('cocktail.servingsMore')}
                  disabled={servings >= MAX_SERVINGS}
                  onClick={() => setServings((n) => clampServings(n + 1))}
                  className="size-8 rounded-full border border-input-border disabled:opacity-40"
                >
                  +
                </button>
              </div>
              <div
                className="flex rounded-full border border-border p-0.5"
                role="radiogroup"
                aria-labelledby={ids.units}
              >
                <span id={ids.units} className="sr-only">
                  {t('cocktail.units')}
                </span>
                {(['ml', 'oz'] as UnitSystem[]).map((value) => (
                  <button
                    key={value}
                    type="button"
                    role="radio"
                    aria-checked={system === value}
                    onClick={() => setSystem(value)}
                    className={`rounded-full px-3 py-1 ${
                      system === value ? 'bg-accent text-on-accent' : 'text-muted hover:text-text'
                    }`}
                  >
                    {t(`units.${value}`)}
                  </button>
                ))}
              </div>
            </div>
          </div>
          <ul className="mt-4 divide-y divide-border rounded-2xl border border-border bg-surface">
            {cocktail.ingredients.map((line) => (
              <IngredientLine
                key={line.ingredient.slug}
                line={line}
                servings={servings}
                system={system}
                inShopping={shopping?.includes(line.ingredient.slug) ?? false}
              />
            ))}
          </ul>
          <ShoppingButton slug={cocktail.slug} />
        </section>

        {cocktail.instructions.length > 0 && (
          <section aria-labelledby={ids.steps}>
            <h2 id={ids.steps} className="text-xl font-semibold">
              {t('cocktail.steps')}
            </h2>
            <ol className="mt-3 flex list-decimal flex-col gap-2 pl-6 marker:text-muted">
              {cocktail.instructions.map((step, index) => (
                <li key={index} className="whitespace-pre-line">
                  {step}
                </li>
              ))}
            </ol>
          </section>
        )}

        {cocktail.description && (
          <section aria-labelledby={ids.description}>
            <h2 id={ids.description} className="text-xl font-semibold">
              {t('cocktail.description')}
            </h2>
            <p className="mt-3 whitespace-pre-line">{cocktail.description}</p>
          </section>
        )}

        <RatingSection slug={cocktail.slug} />
      </div>
    </article>
  )
}

function IngredientLine({
  line,
  servings,
  system,
  inShopping,
}: {
  line: RecipeLine
  servings: number
  system: UnitSystem
  inShopping: boolean
}) {
  const { t, i18n } = useTranslation()
  const language = useLanguage()
  const bar = useBar()
  const inBar = bar.has(line.ingredient.slug)
  // Как в подборе: сначала замена из бара, потом базовая (сахарный сироп → сахар).
  // Сам базовый ингредиент не отмечаем — он «есть» всегда; без бара отметок нет вовсе.
  const substituteInBar =
    inBar || line.ingredient.is_basic || bar.slugs.length === 0
      ? undefined
      : (line.substitutes.find((substitute) => bar.has(substitute.slug)) ??
        line.substitutes.find((substitute) => substitute.is_basic))
  const amount = displayAmount(line.amount, line.unit, servings, system, i18n.language)
  // Ключ единицы вычисляется во время выполнения — типизированный t тут не поможет.
  const unitLabel = amount.unit
    ? (t as unknown as (key: string, options?: object) => string)(`units.${amount.unit}`, {
        count: amount.count,
      })
    : null
  const quantity =
    amount.value !== null
      ? `${amount.value} ${unitLabel}`
      : amount.unit === 'top'
        ? unitLabel
        : line.amount_text // исходная запись источника («1 bottle»)

  return (
    <li className="flex flex-col gap-1 px-4 py-3">
      <div className="flex items-baseline justify-between gap-4">
        <span>
          <Link
            to={localePath(language, `/ingredients/${line.ingredient.slug}`)}
            className="hover:text-accent"
          >
            {line.ingredient.name}
          </Link>
          <FallbackMark show={line.ingredient.is_fallback} />
          {line.is_optional && (
            <span className="ml-2 text-sm text-muted">({t('cocktail.optional')})</span>
          )}
          {inBar && (
            <span className="ml-2 inline-flex items-center gap-1 text-sm text-success">
              <svg viewBox="0 0 20 20" className="size-3.5" aria-hidden="true">
                <path d="M4 10.5l4 4 8-9" stroke="currentColor" strokeWidth="2.2" fill="none" />
              </svg>
              {t('cocktail.inBar')}
            </span>
          )}
          {inShopping && !inBar && (
            <span className="ml-2 text-sm text-muted">· {t('personal.inShoppingList')}</span>
          )}
          {substituteInBar && (
            <span className="ml-2 text-sm text-muted">
              ↺ {t('cocktail.substituteInBar', { name: substituteInBar.name })}
            </span>
          )}
        </span>
        <span
          className="shrink-0 text-right font-medium tabular-nums"
          // Исходная запись из TheCocktailDB не переводится.
          lang={
            amount.value === null && amount.unit !== 'top' && line.amount_text ? 'en' : undefined
          }
        >
          {quantity ?? (NO_AMOUNT_HINT.has(line.ingredient.slug) ? null : t('cocktail.toTaste'))}
        </span>
      </div>
      {line.substitutes.length > 0 && (
        <p className="text-sm text-muted">
          {t('cocktail.substitutes')}{' '}
          {line.substitutes.map((substitute, index) => (
            <span key={substitute.slug}>
              {index > 0 && ', '}
              <Link to={localePath(language, `/ingredients/${substitute.slug}`)} className="link">
                {substitute.name}
              </Link>
              {substitute.note && ` — ${substitute.note}`}
            </span>
          ))}
        </p>
      )}
    </li>
  )
}
