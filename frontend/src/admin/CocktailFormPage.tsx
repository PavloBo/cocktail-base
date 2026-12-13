import { INPUT_CLASS } from '../account/Form'
import type { TFunction } from 'i18next'
import { useEffect, useId, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router'
import { useGlasses, useMethods } from '../api/catalog'
import { localePath, useLanguage } from '../i18n/useLanguage'
import { RECIPE_UNITS, type RecipeUnit } from '../recipes/api'
import {
  ADMIN_LOCALES,
  adminApi,
  useAdminCocktail,
  useAdminList,
  useAdminMutation,
  useAdminTags,
  type AdminCocktail,
  type AdminCocktailInput,
  type AdminLocale,
} from './api'
import { LeaveWarning } from '../components/LeaveWarning'
import { useDebounced } from '../lib/useDebounced'
import { ImageField } from './ImageField'
import { parseNumber } from './numbers'
import { AdminError, ConfirmDelete, InvalidFields, Labeled, PageTitle } from './ui'
import { useUnsavedGuard } from './useUnsavedGuard'

interface TranslationDraft {
  name: string
  description: string
  steps: string
  is_reviewed: boolean
}

interface LineDraft {
  key: number
  ingredient: string
  amount: string
  unit: RecipeUnit | ''
  amount_text: string
  is_optional: boolean
}

interface Draft {
  slug: string
  translations: Record<AdminLocale, TranslationDraft>
  glass: string
  method: string
  difficulty: string
  abv: string
  popularity: string
  image_url: string
  override: 'auto' | 'yes' | 'no'
  tags: string[]
  lines: LineDraft[]
}

let lineKey = 0
const emptyLine = (): LineDraft => ({
  key: ++lineKey,
  ingredient: '',
  amount: '',
  unit: 'ml',
  amount_text: '',
  is_optional: false,
})

function toDraft(cocktail: AdminCocktail | null): Draft {
  const translations = Object.fromEntries(
    ADMIN_LOCALES.map((locale) => {
      const value = cocktail?.translations[locale]
      return [
        locale,
        {
          name: value?.name ?? '',
          description: value?.description ?? '',
          steps: (value?.instructions ?? []).join('\n'),
          is_reviewed: value?.is_reviewed ?? true,
        },
      ]
    }),
  ) as Record<AdminLocale, TranslationDraft>
  return {
    slug: cocktail?.slug ?? '',
    translations,
    glass: cocktail?.glass ?? '',
    method: cocktail?.method ?? '',
    difficulty: cocktail?.difficulty?.toString() ?? '',
    abv: cocktail?.abv_estimate?.toString() ?? '',
    popularity: String(cocktail?.popularity ?? 0),
    image_url: cocktail?.image_url ?? '',
    override:
      cocktail?.is_alcoholic_override == null
        ? 'auto'
        : cocktail.is_alcoholic_override
          ? 'yes'
          : 'no',
    tags: cocktail?.tags ?? [],
    lines: cocktail?.ingredients.length
      ? cocktail.ingredients.map((line) => ({
          key: ++lineKey,
          ingredient: line.ingredient,
          amount: line.amount?.toString() ?? '',
          unit: line.unit ?? '',
          amount_text: line.amount_text ?? '',
          is_optional: line.is_optional,
        }))
      : [emptyLine()],
  }
}

const numberOrNull = (value: string) => parseNumber(value) ?? null

/** Что не так в форме — до отправки: неразборчивые числа и перевод без названия. */
function problems(draft: Draft, t: TFunction): string[] {
  const found: string[] = []
  for (const locale of ADMIN_LOCALES) {
    const value = draft.translations[locale]
    const hasText = value.description.trim() || value.steps.trim()
    // Без названия перевод не сохраняется: молча терять описание и шаги нельзя.
    if (!value.name.trim() && (locale === 'en' || hasText))
      found.push(`${t('admin.name')} (${t(`admin.locales.${locale}`)})`)
  }
  if (parseNumber(draft.abv) === undefined) found.push(t('admin.cocktails.abv'))
  if (parseNumber(draft.popularity) === undefined) found.push(t('admin.cocktails.popularity'))
  draft.lines.forEach((line, index) => {
    if (parseNumber(line.amount) === undefined)
      found.push(`${t('admin.cocktails.amount')} ${index + 1}`)
  })
  return found
}

function toInput(draft: Draft): AdminCocktailInput {
  const translations: AdminCocktailInput['translations'] = {}
  for (const locale of ADMIN_LOCALES) {
    const value = draft.translations[locale]
    // Пустое название на ru/uk — перевода нет (английский обязателен, это проверит сервер).
    if (!value.name.trim() && locale !== 'en') continue
    translations[locale] = {
      name: value.name.trim(),
      description: value.description.trim() || null,
      instructions: value.steps
        .split('\n')
        .map((step) => step.trim())
        .filter(Boolean),
      is_reviewed: value.is_reviewed,
    }
  }
  return {
    slug: draft.slug.trim(),
    translations,
    glass: draft.glass || null,
    method: draft.method || null,
    difficulty: numberOrNull(draft.difficulty),
    abv_estimate: numberOrNull(draft.abv),
    popularity: numberOrNull(draft.popularity) ?? 0,
    image_url: draft.image_url || null,
    is_alcoholic_override: draft.override === 'auto' ? null : draft.override === 'yes',
    tags: draft.tags,
    ingredients: draft.lines
      .filter((line) => line.ingredient.trim())
      .map((line) => ({
        ingredient: line.ingredient.trim(),
        amount: numberOrNull(line.amount),
        unit: line.unit || null,
        amount_text: line.amount_text.trim() || null,
        is_optional: line.is_optional,
      })),
  }
}

/** Поле ингредиента строки: slug с подсказками из публичных ингредиентов. */
function IngredientInput({
  id,
  value,
  onChange,
}: {
  id: string
  value: string
  onChange: (value: string) => void
}) {
  const { t } = useTranslation()
  // Подсказки — после паузы в наборе, а не запросом на каждую букву.
  const query = useDebounced(value.trim(), 250)
  const options = useAdminList('ingredients', { q: query, pageSize: 20 })
  return (
    <>
      <input
        id={id}
        className={INPUT_CLASS}
        list={`${id}-options`}
        value={value}
        maxLength={100}
        placeholder={t('admin.cocktails.ingredientPlaceholder')}
        onChange={(event) => onChange(event.target.value)}
      />
      <datalist id={`${id}-options`}>
        {options.data?.items.map((item) => (
          <option key={item.id} value={item.slug}>
            {item.name}
          </option>
        ))}
      </datalist>
    </>
  )
}

function CocktailForm({ cocktail }: { cocktail: AdminCocktail | null }) {
  const { t } = useTranslation()
  const language = useLanguage()
  const navigate = useNavigate()
  const glasses = useGlasses()
  const methods = useMethods()
  const tags = useAdminTags()
  const [draft, setDraft] = useState(() => toDraft(cocktail))
  const [saved, setSaved] = useState(false)
  const [dirty, setDirty] = useState(false)
  const [invalid, setInvalid] = useState<string[]>([])
  const [createdId, setCreatedId] = useState<number | null>(null)
  const [deleted, setDeleted] = useState(false)
  const save = useAdminMutation(adminApi.saveCocktail)
  const remove = useAdminMutation(adminApi.deleteCocktail, { removes: 'cocktails' })
  const blocker = useUnsavedGuard(dirty)
  const id = useId()

  // Переход к созданной записи — после того, как форма перестала быть «грязной».
  useEffect(() => {
    if (createdId != null)
      void navigate(localePath(language, `/admin/cocktails/${createdId}`), { replace: true })
  }, [createdId, language, navigate])
  useEffect(() => {
    if (deleted) void navigate(localePath(language, '/admin/cocktails'))
  }, [deleted, language, navigate])

  const update = (patch: Partial<Draft>) => {
    setSaved(false)
    setDirty(true)
    setDraft((current) => ({ ...current, ...patch }))
  }
  const updateTranslation = (locale: AdminLocale, patch: Partial<TranslationDraft>) =>
    update({
      translations: {
        ...draft.translations,
        [locale]: { ...draft.translations[locale], ...patch },
      },
    })
  const updateLine = (key: number, patch: Partial<LineDraft>) =>
    update({ lines: draft.lines.map((line) => (line.key === key ? { ...line, ...patch } : line)) })

  const submit = (event: FormEvent) => {
    event.preventDefault()
    const found = problems(draft, t)
    setInvalid(found)
    if (found.length > 0) return
    save.mutate(
      { id: cocktail?.id ?? null, body: toInput(draft) },
      {
        onSuccess: (result) => {
          setSaved(true)
          setDirty(false)
          if (!cocktail) setCreatedId(result.id)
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
            required
            pattern="[a-z0-9]+(-[a-z0-9]+)*"
            onChange={(event) => update({ slug: event.target.value })}
          />
        </Labeled>
        {cocktail && (
          <p className="self-end text-sm text-muted">
            {cocktail.is_alcoholic ? t('admin.alcoholic') : t('admin.nonAlcoholic')}
            {cocktail.external_id && ` · TheCocktailDB #${cocktail.external_id}`}
          </p>
        )}
      </div>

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
                rows={2}
                maxLength={2000}
                value={value.description}
                onChange={(event) => updateTranslation(locale, { description: event.target.value })}
              />
            </Labeled>
            <Labeled label={t('admin.cocktails.steps')} id={`${base}-steps`}>
              <textarea
                id={`${base}-steps`}
                className={INPUT_CLASS}
                rows={4}
                value={value.steps}
                onChange={(event) => updateTranslation(locale, { steps: event.target.value })}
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
            {locale !== 'en' && (value.name || value.description || value.steps) && (
              <button
                type="button"
                className="link self-start text-sm"
                onClick={() => updateTranslation(locale, { name: '', description: '', steps: '' })}
              >
                {t('admin.removeTranslation')}
              </button>
            )}
          </fieldset>
        )
      })}

      <div className="grid gap-4 sm:grid-cols-3">
        <Labeled label={t('admin.cocktails.glass')} id={`${id}-glass`}>
          <select
            id={`${id}-glass`}
            className={INPUT_CLASS}
            value={draft.glass}
            onChange={(event) => update({ glass: event.target.value })}
          >
            <option value="">—</option>
            {glasses.data?.map((glass) => (
              <option key={glass.slug} value={glass.slug}>
                {glass.name}
              </option>
            ))}
          </select>
        </Labeled>
        <Labeled label={t('admin.cocktails.method')} id={`${id}-method`}>
          <select
            id={`${id}-method`}
            className={INPUT_CLASS}
            value={draft.method}
            onChange={(event) => update({ method: event.target.value })}
          >
            <option value="">—</option>
            {methods.data?.map((method) => (
              <option key={method.slug} value={method.slug}>
                {method.name}
              </option>
            ))}
          </select>
        </Labeled>
        <Labeled label={t('admin.cocktails.difficulty')} id={`${id}-difficulty`}>
          <select
            id={`${id}-difficulty`}
            className={INPUT_CLASS}
            value={draft.difficulty}
            onChange={(event) => update({ difficulty: event.target.value })}
          >
            <option value="">—</option>
            {(['1', '2', '3'] as const).map((level) => (
              <option key={level} value={level}>
                {t(`difficulty.${level}`)}
              </option>
            ))}
          </select>
        </Labeled>
        <Labeled label={t('admin.cocktails.abv')} id={`${id}-abv`}>
          <input
            id={`${id}-abv`}
            className={INPUT_CLASS}
            inputMode="decimal"
            value={draft.abv}
            onChange={(event) => update({ abv: event.target.value })}
          />
        </Labeled>
        <Labeled label={t('admin.cocktails.popularity')} id={`${id}-popularity`}>
          <input
            id={`${id}-popularity`}
            className={INPUT_CLASS}
            inputMode="numeric"
            value={draft.popularity}
            onChange={(event) => update({ popularity: event.target.value })}
          />
        </Labeled>
        <Labeled label={t('admin.cocktails.override')} id={`${id}-override`}>
          <select
            id={`${id}-override`}
            className={INPUT_CLASS}
            value={draft.override}
            onChange={(event) => update({ override: event.target.value as Draft['override'] })}
          >
            <option value="auto">{t('admin.cocktails.overrideAuto')}</option>
            <option value="yes">{t('admin.alcoholic')}</option>
            <option value="no">{t('admin.nonAlcoholic')}</option>
          </select>
        </Labeled>
      </div>

      <ImageField value={draft.image_url} onChange={(image_url) => update({ image_url })} />

      <fieldset className="flex flex-col gap-3">
        <legend className="mb-2 text-lg font-semibold">{t('admin.cocktails.ingredients')}</legend>
        <ol className="flex flex-col gap-3">
          {draft.lines.map((line, index) => {
            const base = `${id}-line-${line.key}`
            return (
              <li
                key={line.key}
                className="flex flex-wrap items-end gap-3 rounded-2xl border border-border p-3"
              >
                <div className="min-w-48 flex-1">
                  <Labeled
                    label={`${t('admin.cocktails.ingredient')} ${index + 1}`}
                    id={`${base}-ingredient`}
                  >
                    <IngredientInput
                      id={`${base}-ingredient`}
                      value={line.ingredient}
                      onChange={(ingredient) => updateLine(line.key, { ingredient })}
                    />
                  </Labeled>
                </div>
                <div className="w-24">
                  <Labeled label={t('admin.cocktails.amount')} id={`${base}-amount`}>
                    <input
                      id={`${base}-amount`}
                      className={INPUT_CLASS}
                      inputMode="decimal"
                      value={line.amount}
                      onChange={(event) => updateLine(line.key, { amount: event.target.value })}
                    />
                  </Labeled>
                </div>
                <div className="w-32">
                  <Labeled label={t('admin.cocktails.unit')} id={`${base}-unit`}>
                    <select
                      id={`${base}-unit`}
                      className={INPUT_CLASS}
                      value={line.unit}
                      onChange={(event) =>
                        updateLine(line.key, { unit: event.target.value as LineDraft['unit'] })
                      }
                    >
                      <option value="">—</option>
                      {RECIPE_UNITS.map((unit) => (
                        <option key={unit} value={unit}>
                          {unit}
                        </option>
                      ))}
                    </select>
                  </Labeled>
                </div>
                <div className="w-40">
                  <Labeled label={t('admin.cocktails.amountText')} id={`${base}-text`}>
                    <input
                      id={`${base}-text`}
                      className={INPUT_CLASS}
                      maxLength={100}
                      value={line.amount_text}
                      onChange={(event) =>
                        updateLine(line.key, { amount_text: event.target.value })
                      }
                    />
                  </Labeled>
                </div>
                <label className="flex items-center gap-2 pb-2 text-sm">
                  <input
                    type="checkbox"
                    checked={line.is_optional}
                    onChange={(event) =>
                      updateLine(line.key, { is_optional: event.target.checked })
                    }
                  />
                  {t('admin.cocktails.optional')}
                </label>
                <button
                  type="button"
                  className="link pb-2 text-sm"
                  disabled={draft.lines.length === 1}
                  onClick={() =>
                    update({ lines: draft.lines.filter((other) => other.key !== line.key) })
                  }
                >
                  {t('admin.cocktails.removeLine')}
                </button>
              </li>
            )
          })}
        </ol>
        <button
          type="button"
          className="btn btn-secondary self-start"
          onClick={() => update({ lines: [...draft.lines, emptyLine()] })}
        >
          {t('admin.cocktails.addLine')}
        </button>
      </fieldset>

      <fieldset>
        <legend className="mb-2 text-lg font-semibold">{t('admin.sections.tags')}</legend>
        <ul className="flex flex-wrap gap-x-4 gap-y-2">
          {tags.data?.map((tag) => (
            <li key={tag.id}>
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={draft.tags.includes(tag.slug)}
                  onChange={(event) =>
                    update({
                      tags: event.target.checked
                        ? [...draft.tags, tag.slug]
                        : draft.tags.filter((slug) => slug !== tag.slug),
                    })
                  }
                />
                {tag.translations[language] ?? tag.translations.en ?? tag.slug}
              </label>
            </li>
          ))}
        </ul>
      </fieldset>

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
        {cocktail && (
          <>
            <Link to={localePath(language, `/cocktails/${cocktail.slug}`)} className="link text-sm">
              {t('admin.openPublic')}
            </Link>
            <span className="ml-auto">
              <ConfirmDelete
                pending={remove.isPending}
                warning={
                  cocktail.favorite_count + cocktail.rating_count > 0
                    ? t('admin.cocktails.deleteLoses', {
                        favorites: cocktail.favorite_count,
                        ratings: cocktail.rating_count,
                      })
                    : undefined
                }
                onConfirm={() =>
                  remove.mutate(cocktail.id, {
                    onSuccess: () => {
                      setDirty(false)
                      setDeleted(true)
                    },
                  })
                }
              />
            </span>
          </>
        )}
      </div>
      {cocktail?.external_id && (
        <p className="text-xs text-muted">{t('admin.cocktails.deleteHint')}</p>
      )}
    </form>
  )
}

export function NewCocktailPage() {
  const { t } = useTranslation()
  return (
    <div className="flex flex-col gap-6">
      <PageTitle>{t('admin.cocktails.new')}</PageTitle>
      <CocktailForm cocktail={null} />
    </div>
  )
}

export function EditCocktailPage() {
  const { t } = useTranslation()
  const id = Number(useParams().id)
  const cocktail = useAdminCocktail(id)
  return (
    <div className="flex flex-col gap-6">
      <PageTitle>{cocktail.data?.translations.en?.name ?? t('admin.cocktails.edit')}</PageTitle>
      {cocktail.isPending && <p className="text-muted">{t('common.loading')}</p>}
      <AdminError error={cocktail.error} />
      {/* Форма берёт данные один раз: обновление кеша после сохранения её не сбрасывает. */}
      {cocktail.data && <CocktailForm key={cocktail.data.id} cocktail={cocktail.data} />}
    </div>
  )
}
