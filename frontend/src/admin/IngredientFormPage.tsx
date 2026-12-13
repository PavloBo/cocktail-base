import { INPUT_CLASS } from '../account/Form'
import { useEffect, useId, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router'
import { localePath, useLanguage } from '../i18n/useLanguage'
import {
  ADMIN_LOCALES,
  adminApi,
  useAdminCategories,
  useAdminIngredient,
  useAdminMutation,
  type AdminIngredient,
  type AdminIngredientInput,
  type AdminLocale,
  type IngredientTranslation,
} from './api'
import { LeaveWarning } from '../components/LeaveWarning'
import { ImageField } from './ImageField'
import { parseNumber } from './numbers'
import { AdminError, ConfirmDelete, InvalidFields, Labeled, PageTitle } from './ui'
import { useUnsavedGuard } from './useUnsavedGuard'

interface Draft {
  slug: string
  translations: Record<AdminLocale, { name: string; description: string; is_reviewed: boolean }>
  category: string
  is_alcoholic: boolean
  abv: string
  is_basic: boolean
  image_url: string
}

function toDraft(ingredient: AdminIngredient | null): Draft {
  return {
    slug: ingredient?.slug ?? '',
    translations: Object.fromEntries(
      ADMIN_LOCALES.map((locale) => {
        const value = ingredient?.translations[locale]
        return [
          locale,
          {
            name: value?.name ?? '',
            description: value?.description ?? '',
            is_reviewed: value?.is_reviewed ?? true,
          },
        ]
      }),
    ) as Draft['translations'],
    category: ingredient?.category ?? '',
    is_alcoholic: ingredient?.is_alcoholic ?? false,
    abv: ingredient?.abv?.toString() ?? '',
    is_basic: ingredient?.is_basic ?? false,
    image_url: ingredient?.image_url ?? '',
  }
}

function toInput(draft: Draft): AdminIngredientInput {
  const translations: Partial<Record<AdminLocale, IngredientTranslation>> = {}
  for (const locale of ADMIN_LOCALES) {
    const value = draft.translations[locale]
    if (!value.name.trim() && locale !== 'en') continue
    translations[locale] = {
      name: value.name.trim(),
      description: value.description.trim() || null,
      is_reviewed: value.is_reviewed,
    }
  }
  const abv = draft.abv.trim()
  return {
    slug: draft.slug.trim(),
    translations,
    category: draft.category || null,
    is_alcoholic: draft.is_alcoholic,
    abv: draft.is_alcoholic && abv ? (parseNumber(abv) ?? null) : null,
    is_basic: draft.is_basic,
    image_url: draft.image_url || null,
  }
}

function IngredientForm({ ingredient }: { ingredient: AdminIngredient | null }) {
  const { t } = useTranslation()
  const language = useLanguage()
  const navigate = useNavigate()
  const categories = useAdminCategories()
  const [draft, setDraft] = useState(() => toDraft(ingredient))
  const [saved, setSaved] = useState(false)
  const [dirty, setDirty] = useState(false)
  const [invalid, setInvalid] = useState<string[]>([])
  const [leaveTo, setLeaveTo] = useState<string | null>(null)
  const save = useAdminMutation(adminApi.saveIngredient)
  const remove = useAdminMutation(adminApi.deleteIngredient, { removes: 'ingredients' })
  const blocker = useUnsavedGuard(dirty)
  const id = useId()

  // Переход после сохранения или удаления — когда форма уже не «грязная».
  useEffect(() => {
    if (leaveTo) void navigate(localePath(language, leaveTo), { replace: true })
  }, [leaveTo, language, navigate])

  const update = (patch: Partial<Draft>) => {
    setSaved(false)
    setDirty(true)
    setDraft((current) => ({ ...current, ...patch }))
  }
  const updateTranslation = (locale: AdminLocale, patch: Partial<Draft['translations']['en']>) =>
    update({
      translations: {
        ...draft.translations,
        [locale]: { ...draft.translations[locale], ...patch },
      },
    })

  const submit = (event: FormEvent) => {
    event.preventDefault()
    const found: string[] = []
    for (const locale of ADMIN_LOCALES) {
      const value = draft.translations[locale]
      if (!value.name.trim() && (locale === 'en' || value.description.trim()))
        found.push(`${t('admin.name')} (${t(`admin.locales.${locale}`)})`)
    }
    if (draft.is_alcoholic && parseNumber(draft.abv) === undefined)
      found.push(t('admin.ingredients.abv'))
    setInvalid(found)
    if (found.length > 0) return
    save.mutate(
      { id: ingredient?.id ?? null, body: toInput(draft) },
      {
        onSuccess: (result) => {
          setSaved(true)
          setDirty(false)
          if (!ingredient) setLeaveTo(`/admin/ingredients/${result.id}`)
        },
      },
    )
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-6">
      <div className="grid gap-4 sm:grid-cols-2">
        <Labeled label="slug" id={`${id}-slug`}>
          <input
            id={`${id}-slug`}
            className={`${INPUT_CLASS} font-mono`}
            value={draft.slug}
            maxLength={100}
            onChange={(event) => update({ slug: event.target.value })}
          />
        </Labeled>
        <Labeled label={t('admin.ingredients.category')} id={`${id}-category`}>
          <select
            id={`${id}-category`}
            className={INPUT_CLASS}
            value={draft.category}
            onChange={(event) => update({ category: event.target.value })}
          >
            <option value="">—</option>
            {categories.data?.map((category) => (
              <option key={category.id} value={category.slug}>
                {category.translations[language] ?? category.translations.en ?? category.slug}
              </option>
            ))}
          </select>
        </Labeled>
      </div>
      <div className="flex flex-wrap items-end gap-6">
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={draft.is_alcoholic}
            onChange={(event) => update({ is_alcoholic: event.target.checked })}
          />
          {t('admin.alcoholic')}
        </label>
        {draft.is_alcoholic && (
          <div className="w-32">
            <Labeled label={t('admin.ingredients.abv')} id={`${id}-abv`}>
              <input
                id={`${id}-abv`}
                className={INPUT_CLASS}
                inputMode="decimal"
                value={draft.abv}
                onChange={(event) => update({ abv: event.target.value })}
              />
            </Labeled>
          </div>
        )}
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={draft.is_basic}
            onChange={(event) => update({ is_basic: event.target.checked })}
          />
          {t('admin.ingredients.basic')}
        </label>
      </div>
      {ingredient && (
        <p className="text-sm text-muted">
          {t('admin.ingredients.usedIn', { count: ingredient.cocktail_count })}
          {ingredient.private_recipe_count > 0 &&
            ` · ${t('admin.ingredients.inPrivate', { count: ingredient.private_recipe_count })}`}
          {ingredient.external_id && ` · TheCocktailDB #${ingredient.external_id}`}
        </p>
      )}

      {ADMIN_LOCALES.map((locale) => {
        const value = draft.translations[locale]
        const base = `${id}-${locale}`
        return (
          <fieldset
            key={locale}
            className="flex flex-col gap-3 rounded-2xl border border-border p-4"
          >
            <legend className="px-1 font-semibold">
              {t(`admin.locales.${locale}`)}
              {locale === 'en' && (
                <span className="ml-2 text-xs text-muted">{t('admin.required')}</span>
              )}
            </legend>
            <Labeled label={t('admin.name')} id={`${base}-name`}>
              <input
                id={`${base}-name`}
                className={INPUT_CLASS}
                value={value.name}
                maxLength={150}
                onChange={(event) => updateTranslation(locale, { name: event.target.value })}
              />
            </Labeled>
            <Labeled label={t('admin.description')} id={`${base}-description`}>
              <textarea
                id={`${base}-description`}
                className={INPUT_CLASS}
                rows={3}
                maxLength={2000}
                value={value.description}
                onChange={(event) => updateTranslation(locale, { description: event.target.value })}
              />
            </Labeled>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={value.is_reviewed}
                onChange={(event) =>
                  updateTranslation(locale, { is_reviewed: event.target.checked })
                }
              />
              {t('admin.reviewed')}
            </label>
            {locale !== 'en' && (value.name || value.description) && (
              <button
                type="button"
                className="link self-start text-sm"
                onClick={() => updateTranslation(locale, { name: '', description: '' })}
              >
                {t('admin.removeTranslation')}
              </button>
            )}
          </fieldset>
        )
      })}

      <ImageField value={draft.image_url} onChange={(image_url) => update({ image_url })} />

      <InvalidFields fields={invalid} />
      <AdminError error={save.error ?? remove.error} />
      {blocker.state === 'blocked' && (
        <LeaveWarning onLeave={() => blocker.proceed()} onStay={() => blocker.reset()} />
      )}
      {saved && (
        <p role="status" className="text-sm text-accent">
          {t('admin.saved')}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" className="btn btn-primary" disabled={save.isPending}>
          {t('admin.save')}
        </button>
        {ingredient && (
          <>
            <Link
              to={localePath(language, `/ingredients/${ingredient.slug}`)}
              className="link text-sm"
            >
              {t('admin.openPublic')}
            </Link>
            <Link
              to={localePath(language, `/admin/substitutions?ingredient=${ingredient.slug}`)}
              className="link text-sm"
            >
              {t('admin.sections.substitutions')}
            </Link>
            <span className="ml-auto">
              <ConfirmDelete
                pending={remove.isPending}
                onConfirm={() =>
                  remove.mutate(ingredient.id, {
                    onSuccess: () => {
                      setDirty(false)
                      setLeaveTo('/admin/ingredients')
                    },
                  })
                }
              />
            </span>
          </>
        )}
      </div>
    </form>
  )
}

export function NewIngredientPage() {
  const { t } = useTranslation()
  return (
    <div className="flex flex-col gap-6">
      <PageTitle>{t('admin.ingredients.new')}</PageTitle>
      <IngredientForm ingredient={null} />
    </div>
  )
}

export function EditIngredientPage() {
  const { t } = useTranslation()
  const id = Number(useParams().id)
  const ingredient = useAdminIngredient(id)
  return (
    <div className="flex flex-col gap-6">
      <PageTitle>{ingredient.data?.translations.en?.name ?? t('admin.ingredients.edit')}</PageTitle>
      {ingredient.isPending && <p className="text-muted">{t('common.loading')}</p>}
      <AdminError error={ingredient.error} />
      {ingredient.data && <IngredientForm key={ingredient.data.id} ingredient={ingredient.data} />}
    </div>
  )
}
