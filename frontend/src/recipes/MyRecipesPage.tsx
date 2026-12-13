import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { INPUT_CLASS } from '../account/Form'
import { useAgeGate } from '../age-gate/context'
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
  // После удаления строки фокус уходит на заголовок, а не в начало страницы.
  const titleRef = useRef<HTMLHeadingElement>(null)
  const title = (
    <h1 ref={titleRef} tabIndex={-1} className="text-3xl font-semibold tracking-tight">
      {t('recipes.title')}
    </h1>
  )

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
                <RecipeRow
                  key={recipe.id}
                  recipe={recipe}
                  onDeleted={() => titleRef.current?.focus()}
                />
              ))}
            </ul>
          )}
        </>
      )}
      <OwnIngredientsSection />
    </div>
  )
}

/**
 * «Удалить» с подтверждением на месте: «Да, удалить» получает фокус, «Отмена»
 * возвращает его на «Удалить».
 */
function ConfirmDelete({
  name,
  onConfirm,
  children,
}: {
  name: string
  onConfirm: () => Promise<boolean>
  children?: ReactNode
}) {
  const { t } = useTranslation()
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState(false)
  const yes = useRef<HTMLButtonElement>(null)
  const deleteButton = useRef<HTMLButtonElement>(null)
  const returnFocus = useRef(false)
  useEffect(() => {
    if (confirming) yes.current?.focus()
    else if (returnFocus.current) deleteButton.current?.focus()
  }, [confirming])

  const confirm = async () => {
    setBusy(true)
    const done = await onConfirm()
    if (!done) {
      setBusy(false)
      returnFocus.current = true
      setConfirming(false)
    }
  }

  if (confirming) {
    return (
      <div
        className="flex flex-wrap items-center gap-3 text-sm"
        role="group"
        aria-label={t('recipes.deleteLabel', { name })}
      >
        <span>{t('recipes.deleteConfirm', { name })}</span>
        <button
          ref={yes}
          type="button"
          disabled={busy}
          onClick={() => void confirm()}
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
    )
  }
  return (
    <div className="flex items-center gap-4 text-sm">
      {children}
      <button
        ref={deleteButton}
        type="button"
        aria-label={t('recipes.deleteLabel', { name })}
        onClick={() => setConfirming(true)}
        className="link text-warning"
      >
        {t('recipes.delete')}
      </button>
    </div>
  )
}

function ErrorLine({ code }: { code: string | null }) {
  const { t } = useTranslation()
  if (!code) return null
  return (
    <p role="alert" className="text-sm text-warning">
      {t(`recipes.errors.${code}` as 'recipes.errors.failed', {
        defaultValue: t('recipes.errors.failed'),
      })}
    </p>
  )
}

/** Код ошибки удаления: «уже нет» — не ошибка, прочее — «не удалось удалить». */
function deleteError(error: unknown): string | null {
  const code = recipeErrorCode(error)
  if (code === 'not_found') return null
  return code === 'failed' ? 'deleteFailed' : code
}

function RecipeRow({ recipe, onDeleted }: { recipe: RecipeItem; onDeleted: () => void }) {
  const { t } = useTranslation()
  const language = useLanguage()
  const actions = useRecipeActions()
  const [error, setError] = useState<string | null>(null)

  const remove = async () => {
    setError(null)
    try {
      await actions.deleteRecipe(recipe.id)
      onDeleted()
      return true
    } catch (caught) {
      const code = deleteError(caught)
      if (code === null) {
        onDeleted()
        return true
      }
      setError(code)
      return false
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
        <ErrorLine code={error} />
      </div>
      <ConfirmDelete name={recipe.name} onConfirm={remove}>
        <Link
          to={localePath(language, `/my-recipes/${recipe.id}/edit`)}
          aria-label={t('recipes.editLabel', { name: recipe.name })}
          className="link"
        >
          {t('recipes.edit')}
        </Link>
      </ConfirmDelete>
    </li>
  )
}

function OwnIngredientsSection() {
  const { t } = useTranslation()
  const heading = useId()
  const headingRef = useRef<HTMLHeadingElement>(null)
  const ingredients = useOwnIngredients()
  return (
    <section aria-labelledby={heading} className="flex flex-col gap-3">
      <h2 id={heading} ref={headingRef} tabIndex={-1} className="text-xl font-semibold">
        {t('recipes.ownIngredients')}
      </h2>
      {/* Без 18+ свои алкогольные ингредиенты скрыты, как и всё алкогольное. */}
      <AlcoholHiddenNotice />
      {ingredients.isPending ? (
        <Loading />
      ) : ingredients.isError ? (
        <LoadError onRetry={() => void ingredients.refetch()} />
      ) : ingredients.data.length === 0 ? (
        <p className="text-sm text-muted">{t('recipes.ownEmpty')}</p>
      ) : (
        <ul className="flex flex-col divide-y divide-border rounded-2xl border border-border">
          {ingredients.data.map((ingredient) => (
            <OwnIngredientRow
              key={ingredient.id}
              ingredient={ingredient}
              onDeleted={() => headingRef.current?.focus()}
            />
          ))}
        </ul>
      )}
    </section>
  )
}

function OwnIngredientRow({
  ingredient,
  onDeleted,
}: {
  ingredient: OwnIngredient
  onDeleted: () => void
}) {
  const { t } = useTranslation()
  const language = useLanguage()
  const actions = useRecipeActions()
  const [editing, setEditing] = useState(false)
  const editButton = useRef<HTMLButtonElement>(null)
  const returnFocus = useRef(false)
  useEffect(() => {
    if (!editing && returnFocus.current) editButton.current?.focus()
  }, [editing])
  // Ошибка помнит, при скольких рецептах случилась: убрали ингредиент из
  // рецептов — устаревшее «используется» больше не показываем.
  const [failure, setFailure] = useState<{ code: string; count: number } | null>(null)
  const error = failure?.count === ingredient.recipe_count ? failure.code : null
  const remove = async () => {
    setFailure(null)
    try {
      await actions.deleteIngredient(ingredient.id)
      onDeleted()
      return true
    } catch (caught) {
      const code = deleteError(caught)
      if (code === null) {
        onDeleted()
        return true
      }
      setFailure({ code, count: ingredient.recipe_count })
      return false
    }
  }
  const close = () => {
    returnFocus.current = true
    setEditing(false)
  }

  if (editing) {
    return (
      <li className="px-4 py-3">
        <OwnIngredientForm ingredient={ingredient} onDone={close} />
      </li>
    )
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
        <ErrorLine code={error} />
      </div>
      <ConfirmDelete name={ingredient.name} onConfirm={remove}>
        <button
          ref={editButton}
          type="button"
          aria-label={t('recipes.editLabel', { name: ingredient.name })}
          onClick={() => setEditing(true)}
          className="link"
        >
          {t('recipes.edit')}
        </button>
      </ConfirmDelete>
    </li>
  )
}

/** Правка своего ингредиента: название, алкогольный ли, крепость. */
function OwnIngredientForm({
  ingredient,
  onDone,
}: {
  ingredient: OwnIngredient
  onDone: () => void
}) {
  const { t } = useTranslation()
  const actions = useRecipeActions()
  const { includeAlcoholic } = useAgeGate()
  const ids = { name: useId(), abv: useId() }
  const [name, setName] = useState(ingredient.name)
  const [alcoholic, setAlcoholic] = useState(ingredient.is_alcoholic)
  const [abv, setAbv] = useState(ingredient.abv === null ? '' : String(ingredient.abv))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const nameInput = useRef<HTMLInputElement>(null)
  useEffect(() => nameInput.current?.focus(), [])

  const save = async (event: FormEvent) => {
    event.preventDefault()
    const abvText = abv.trim().replace(',', '.')
    const abvValue = alcoholic && abvText !== '' ? Number(abvText) : null
    if (!name.trim()) return setError('required')
    if (abvValue !== null && !(abvValue >= 0 && abvValue <= 100)) return setError('abvInvalid')
    setBusy(true)
    setError(null)
    try {
      await actions.updateIngredient(ingredient.id, {
        locale: ingredient.locale,
        name: name.trim(),
        category: ingredient.category?.slug ?? null,
        is_alcoholic: alcoholic,
        abv: abvValue,
      })
      onDone()
    } catch (caught) {
      const code = recipeErrorCode(caught)
      setError(code === 'not_found' ? 'ingredientNotFound' : code)
      setBusy(false)
    }
  }

  return (
    <form onSubmit={(event) => void save(event)} noValidate className="flex flex-col gap-3">
      <div className="flex flex-col gap-1">
        <label htmlFor={ids.name} className="text-sm">
          {t('recipes.ingredientName')}
        </label>
        <input
          ref={nameInput}
          id={ids.name}
          value={name}
          maxLength={150}
          onChange={(event) => setName(event.target.value)}
          className={INPUT_CLASS}
        />
      </div>
      {includeAlcoholic && (
        <div className="flex flex-wrap items-end gap-4">
          <label className="flex items-center gap-2 pb-2 text-sm">
            <input
              type="checkbox"
              checked={alcoholic}
              onChange={(event) => setAlcoholic(event.target.checked)}
            />
            {t('recipes.alcoholic')}
          </label>
          {alcoholic && (
            <div className="flex w-28 flex-col gap-1">
              <label htmlFor={ids.abv} className="text-sm">
                {t('recipes.abv')}
              </label>
              <input
                id={ids.abv}
                inputMode="decimal"
                value={abv}
                onChange={(event) => setAbv(event.target.value)}
                className={INPUT_CLASS}
              />
            </div>
          )}
        </div>
      )}
      <ErrorLine code={error} />
      <div className="flex items-center gap-3">
        <button
          type="submit"
          disabled={busy}
          className="btn btn-secondary px-3 py-1 text-sm disabled:opacity-50"
        >
          {t('recipes.saveIngredient')}
        </button>
        <button type="button" onClick={onDone} className="link text-sm">
          {t('recipes.cancel')}
        </button>
      </div>
    </form>
  )
}
