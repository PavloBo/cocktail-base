import { useEffect, useId, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { useSession } from '../auth/session'
import { AlcoholHiddenNotice } from '../components/AlcoholHiddenNotice'
import { Loading, LoadError } from '../components/QueryState'
import { localePath, useLanguage } from '../i18n/useLanguage'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { NeedLogin } from '../personal/NeedLogin'
import {
  recipeErrorCode,
  useMyRecipes,
  useOwnIngredients,
  useRecipeActions,
  type OwnIngredient,
  type RecipeItem,
} from './api'

export function MyRecipesPage() {
  const { t } = useTranslation()
  const language = useLanguage()
  useDocumentTitle(t('recipes.title'))
  const session = useSession()
  const recipes = useMyRecipes()
  const title = <h1 className="text-3xl font-semibold tracking-tight">{t('recipes.title')}</h1>

  if (session.isPending) return <Loading />
  if (!session.data?.user) return <NeedLogin title={title} />

  return (
    <div className="flex flex-col gap-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex max-w-2xl flex-col gap-2">
          {title}
          <p className="text-muted">{t('recipes.lead')}</p>
        </div>
        <Link to={localePath(language, '/my-recipes/new')} className="btn btn-primary">
          {t('recipes.new')}
        </Link>
      </div>
      {recipes.isPending ? (
        <Loading />
      ) : recipes.isError ? (
        <LoadError onRetry={() => void recipes.refetch()} />
      ) : (
        <>
          {recipes.data.hidden_alcoholic > 0 && <AlcoholHiddenNotice />}
          {recipes.data.items.length === 0 ? (
            <p className="rounded-2xl border border-dashed border-border px-4 py-10 text-center text-muted">
              {t('recipes.empty')}
            </p>
          ) : (
            <ul className="flex flex-col divide-y divide-border rounded-2xl border border-border">
              {recipes.data.items.map((recipe) => (
                <RecipeRow key={recipe.id} recipe={recipe} />
              ))}
            </ul>
          )}
        </>
      )}
      <OwnIngredientsSection />
    </div>
  )
}

function RecipeRow({ recipe }: { recipe: RecipeItem }) {
  const { t } = useTranslation()
  const language = useLanguage()
  const actions = useRecipeActions()
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const yes = useRef<HTMLButtonElement>(null)
  const deleteButton = useRef<HTMLButtonElement>(null)
  const returnFocus = useRef(false)
  useEffect(() => {
    if (confirming) yes.current?.focus()
    else if (returnFocus.current) deleteButton.current?.focus()
  }, [confirming])

  const remove = async () => {
    setBusy(true)
    setError(null)
    try {
      await actions.deleteRecipe(recipe.id)
    } catch (caught) {
      setError(recipeErrorCode(caught))
      setBusy(false)
      setConfirming(false)
    }
  }

  const meta = [recipe.glass?.name, recipe.method?.name].filter(Boolean).join(' · ')
  return (
    <li className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
      <div className="min-w-0">
        <Link
          to={localePath(language, `/cocktails/${recipe.slug}`)}
          className="font-medium hover:text-accent"
        >
          {recipe.name}
        </Link>
        {meta && <p className="text-sm text-muted">{meta}</p>}
        {error && (
          <p role="alert" className="text-sm text-warning">
            {t(`recipes.errors.${error}` as 'recipes.errors.failed', {
              defaultValue: t('recipes.errors.failed'),
            })}
          </p>
        )}
      </div>
      {confirming ? (
        <div className="flex flex-wrap items-center gap-3 text-sm" role="group">
          <span>{t('recipes.deleteConfirm', { name: recipe.name })}</span>
          <button
            ref={yes}
            type="button"
            disabled={busy}
            onClick={() => void remove()}
            className="btn border border-warning px-3 py-1 text-warning"
          >
            {t('recipes.deleteYes')}
          </button>
          <button
            type="button"
            onClick={() => {
              returnFocus.current = true
              setConfirming(false)
            }}
            className="link"
          >
            {t('recipes.cancel')}
          </button>
        </div>
      ) : (
        <div className="flex items-center gap-4 text-sm">
          <Link
            to={localePath(language, `/my-recipes/${recipe.id}/edit`)}
            aria-label={t('recipes.editLabel', { name: recipe.name })}
            className="link"
          >
            {t('recipes.edit')}
          </Link>
          <button
            ref={deleteButton}
            type="button"
            aria-label={t('recipes.deleteLabel', { name: recipe.name })}
            onClick={() => setConfirming(true)}
            className="link text-warning"
          >
            {t('recipes.delete')}
          </button>
        </div>
      )}
    </li>
  )
}

function OwnIngredientsSection() {
  const { t } = useTranslation()
  const heading = useId()
  const ingredients = useOwnIngredients()
  return (
    <section aria-labelledby={heading} className="flex flex-col gap-3">
      <h2 id={heading} className="text-xl font-semibold">
        {t('recipes.ownIngredients')}
      </h2>
      {ingredients.isPending ? (
        <Loading />
      ) : ingredients.isError ? (
        <LoadError onRetry={() => void ingredients.refetch()} />
      ) : ingredients.data.length === 0 ? (
        <p className="text-sm text-muted">{t('recipes.ownEmpty')}</p>
      ) : (
        <ul className="flex flex-col divide-y divide-border rounded-2xl border border-border">
          {ingredients.data.map((ingredient) => (
            <OwnIngredientRow key={ingredient.id} ingredient={ingredient} />
          ))}
        </ul>
      )}
    </section>
  )
}

function OwnIngredientRow({ ingredient }: { ingredient: OwnIngredient }) {
  const { t } = useTranslation()
  const language = useLanguage()
  const actions = useRecipeActions()
  const [busy, setBusy] = useState(false)
  // Ошибка помнит, при скольких рецептах случилась: убрали ингредиент из
  // рецептов — устаревшее «используется» больше не показываем.
  const [failure, setFailure] = useState<{ code: string; count: number } | null>(null)
  const error = failure?.count === ingredient.recipe_count ? failure.code : null
  const remove = async () => {
    setBusy(true)
    setFailure(null)
    try {
      await actions.deleteIngredient(ingredient.id)
    } catch (caught) {
      setFailure({ code: recipeErrorCode(caught), count: ingredient.recipe_count })
      setBusy(false)
    }
  }
  return (
    <li className="flex flex-wrap items-center justify-between gap-3 px-4 py-2">
      <div>
        <Link
          to={localePath(language, `/ingredients/${ingredient.slug}`)}
          className="hover:text-accent"
        >
          {ingredient.name}
        </Link>
        <span className="ml-2 text-sm text-muted">
          {ingredient.recipe_count > 0
            ? t('recipes.usedIn', { count: ingredient.recipe_count })
            : t('recipes.notUsed')}
        </span>
        {error && (
          <p role="alert" className="text-sm text-warning">
            {t(`recipes.errors.${error}` as 'recipes.errors.failed', {
              defaultValue: t('recipes.errors.failed'),
            })}
          </p>
        )}
      </div>
      <button
        type="button"
        disabled={busy}
        aria-label={t('recipes.deleteLabel', { name: ingredient.name })}
        onClick={() => void remove()}
        className="link text-sm text-warning disabled:opacity-50"
      >
        {t('recipes.delete')}
      </button>
    </li>
  )
}
