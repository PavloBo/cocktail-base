import { zodResolver } from '@hookform/resolvers/zod'
import { useEffect, useId, useRef, useState } from 'react'
import { Controller, useFieldArray, useForm, type FieldError, type Path } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Link, useBlocker, useNavigate, useParams } from 'react-router'
import { z } from 'zod'
import { useGlasses, useIngredients, useMethods, MIN_QUERY_LENGTH } from '../api/catalog'
import { INPUT_CLASS } from '../account/Form'
import { AgeGated } from '../age-gate/AgeGated'
import { useAgeGate } from '../age-gate/context'
import { ApiError } from '../api/client'
import { AlcoholHiddenNotice } from '../components/AlcoholHiddenNotice'
import { useSession } from '../auth/session'
import { Loading, LoadError } from '../components/QueryState'
import { LANGUAGE_NAMES, LANGUAGES, type Language } from '../i18n/languages'
import { localePath, useLanguage } from '../i18n/useLanguage'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { NeedLogin } from '../personal/NeedLogin'
import {
  MAX_RECIPE_LINES,
  MAX_RECIPE_STEPS,
  RECIPE_UNITS,
  recipeErrorCode,
  recipeErrorValues,
  useRecipe,
  useRecipeActions,
  type Recipe,
  type RecipeInput,
  type RecipeUnit,
} from './api'

/**
 * Форма своего рецепта (React Hook Form + Zod). Сообщения схемы — ключи
 * `recipes.errors.*`: переводятся при показе.
 */

const chosenIngredient = z.object({
  slug: z.string(),
  name: z.string(),
  is_private: z.boolean().optional(),
})

function parseAmount(value: string): number | null {
  const trimmed = value.trim().replace(',', '.')
  return trimmed === '' ? null : Number(trimmed)
}

/** Количество — как в API: десятичное число, не больше двух знаков после запятой. */
const AMOUNT_FORMAT = /^(?:\d+(?:[.,]\d+)?|[.,]\d+)$/
const AMOUNT_PRECISION = /^(?:\d+(?:[.,]\d{1,2})?|[.,]\d{1,2})$/

const schema = z.object({
  name: z.string().trim().min(1, 'required').max(150, 'tooLong'),
  locale: z.enum(LANGUAGES),
  description: z.string().max(2000, 'tooLong'),
  steps: z.array(z.object({ text: z.string().max(500, 'tooLong') })).max(MAX_RECIPE_STEPS),
  glass: z.string(),
  method: z.string(),
  difficulty: z.string(),
  lines: z
    .array(
      z
        .object({
          ingredient: chosenIngredient
            .nullable()
            .refine((value) => value !== null, { error: 'ingredientRequired' }),
          amount: z
            .string()
            .refine(
              (value) => {
                const amount = parseAmount(value)
                if (amount === null) return true
                return AMOUNT_FORMAT.test(value.trim()) && amount > 0 && amount <= 10000
              },
              { error: 'amountInvalid' },
            )
            .refine(
              (value) =>
                value.trim() === '' ||
                !AMOUNT_FORMAT.test(value.trim()) ||
                AMOUNT_PRECISION.test(value.trim()),
              {
                error: 'amountPrecision',
              },
            ),
          unit: z.string(),
          is_optional: z.boolean(),
        })
        .refine((line) => parseAmount(line.amount) === null || line.unit !== '', {
          error: 'amountNeedsUnit',
          path: ['unit'],
        }),
    )
    .min(1, 'ingredientsRequired')
    .max(MAX_RECIPE_LINES)
    .superRefine((lines, context) => {
      const seen = new Set<string>()
      lines.forEach((line, index) => {
        if (!line.ingredient) return
        if (seen.has(line.ingredient.slug)) {
          context.addIssue({ code: 'custom', message: 'duplicate', path: [index, 'ingredient'] })
        }
        seen.add(line.ingredient.slug)
      })
    }),
})

// В форме ингредиент строки может быть не выбран; после проверки — выбран.
type FormValues = z.input<typeof schema>
type FormOutput = z.output<typeof schema>
type Chosen = z.infer<typeof chosenIngredient>

const EMPTY_LINE: FormValues['lines'][number] = {
  ingredient: null,
  amount: '',
  unit: 'ml',
  is_optional: false,
}

function toForm(recipe: Recipe | null, language: Language): FormValues {
  if (!recipe) {
    return {
      name: '',
      locale: language,
      description: '',
      steps: [{ text: '' }],
      glass: '',
      method: '',
      difficulty: '',
      lines: [EMPTY_LINE],
    }
  }
  return {
    name: recipe.name,
    locale: recipe.locale,
    description: recipe.description ?? '',
    steps: recipe.instructions.length
      ? recipe.instructions.map((text) => ({ text }))
      : [{ text: '' }],
    glass: recipe.glass ?? '',
    method: recipe.method ?? '',
    difficulty: recipe.difficulty ? String(recipe.difficulty) : '',
    lines: recipe.ingredients.map((line) => ({
      ingredient: {
        slug: line.ingredient.slug,
        name: line.ingredient.name,
        is_private: line.ingredient.is_private,
      },
      amount: line.amount === null ? '' : String(line.amount),
      unit: line.unit ?? '',
      is_optional: line.is_optional,
    })),
  }
}

function toInput(values: FormOutput): RecipeInput {
  return {
    locale: values.locale,
    name: values.name.trim(),
    description: values.description.trim() || null,
    // Табуляция (вставка из буфера) сервером не принимается — заменяем пробелом.
    instructions: values.steps.map((step) => step.text.replace(/\t/g, ' ').trim()).filter(Boolean),
    glass: values.glass || null,
    method: values.method || null,
    difficulty: values.difficulty ? Number(values.difficulty) : null,
    ingredients: values.lines.map((line) => {
      const amount = parseAmount(line.amount)
      // Без количества единица ни к чему («по вкусу»), кроме «долить».
      const unit = amount === null && line.unit !== 'top' ? '' : line.unit
      return {
        ingredient: line.ingredient.slug,
        amount,
        unit: (unit || null) as RecipeUnit | null,
        is_optional: line.is_optional,
      }
    }),
  }
}

export function NewRecipePage() {
  return <RecipeFormRoute id={null} />
}

export function EditRecipePage() {
  const { id } = useParams()
  const parsed = Number(id)
  return <RecipeFormRoute id={Number.isInteger(parsed) && parsed > 0 ? parsed : -1} />
}

function RecipeFormRoute({ id }: { id: number | null }) {
  const { t } = useTranslation()
  const language = useLanguage()
  const titleText = id === null ? t('recipes.newTitle') : t('recipes.editTitle')
  useDocumentTitle(titleText)
  const session = useSession()
  const recipe = useRecipe(id !== null && id > 0 ? id : null)
  const title = <h1 className="text-3xl font-semibold tracking-tight">{titleText}</h1>

  if (session.isPending) return <Loading />
  if (!session.data?.user) return <NeedLogin title={title} />
  const back = (
    <Link to={localePath(language, '/my-recipes')} className="link text-sm">
      {t('recipes.backToList')}
    </Link>
  )
  if (id !== null) {
    if (id < 0 || (recipe.isError && recipeErrorCode(recipe.error) === 'not_found')) {
      return (
        <div className="flex flex-col gap-4">
          {title}
          <p className="text-muted">{t('recipes.errors.not_found')}</p>
          {back}
        </div>
      )
    }
    // Алкогольный рецепт без 18+ закрыт, как и его карточка.
    if (recipe.error instanceof ApiError && recipe.error.ageGate) {
      return <AgeGated isAlcoholic>{null}</AgeGated>
    }
    if (recipe.isError) return <LoadError onRetry={() => void recipe.refetch()} />
    if (recipe.isPending) return <Loading />
  }
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      {back}
      {title}
      <RecipeForm key={id ?? 'new'} recipe={id === null ? null : recipe.data!} />
    </div>
  )
}

function ErrorText({ id, error }: { id: string; error: FieldError | undefined }) {
  const { t } = useTranslation()
  if (!error?.message) return null
  return (
    <p id={id} className="text-sm text-warning">
      {t(`recipes.errors.${error.message}` as 'recipes.errors.failed', {
        defaultValue: t('recipes.errors.failed'),
      })}
    </p>
  )
}

function RecipeForm({ recipe }: { recipe: Recipe | null }) {
  const { t } = useTranslation()
  const language = useLanguage()
  const navigate = useNavigate()
  const actions = useRecipeActions()
  const glasses = useGlasses()
  const methods = useMethods()
  const ids = {
    name: useId(),
    locale: useId(),
    localeHint: useId(),
    description: useId(),
    steps: useId(),
    ingredients: useId(),
    glass: useId(),
    method: useId(),
    difficulty: useId(),
    details: useId(),
  }
  const [serverError, setServerError] = useState<string | null>(null)
  const errorBox = useRef<HTMLDivElement>(null)
  // Сохранённый рецепт: переход к карточке — после отрисовки, чтобы блокировка
  // ухода уже знала, что всё сохранено.
  const [savedSlug, setSavedSlug] = useState<string | null>(null)
  const {
    register,
    control,
    handleSubmit,
    getValues,
    setError,
    formState: { errors, isSubmitting, isDirty },
  } = useForm<FormValues, unknown, FormOutput>({
    resolver: zodResolver(schema),
    defaultValues: toForm(recipe, language),
  })
  const steps = useFieldArray({ control, name: 'steps' })
  const lines = useFieldArray({ control, name: 'lines' })
  const linesError = errors.lines?.root ?? (errors.lines as FieldError | undefined)

  // Длинный рецепт не должен теряться от случайного клика по навигации.
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      isDirty && savedSlug === null && currentLocation.pathname !== nextLocation.pathname,
  )

  useEffect(() => {
    if (serverError) errorBox.current?.focus()
  }, [serverError])
  // Закрытие и перезагрузка вкладки — тоже уход: браузер спросит сам.
  useEffect(() => {
    if (!isDirty || savedSlug !== null) return
    const warn = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [isDirty, savedSlug])
  useEffect(() => {
    if (savedSlug) void navigate(localePath(language, `/cocktails/${savedSlug}`))
  }, [savedSlug, navigate, language])

  const submit = handleSubmit(async (values) => {
    setServerError(null)
    try {
      const result = recipe
        ? await actions.updateRecipe(recipe.id, toInput(values))
        : await actions.createRecipe(toInput(values))
      setSavedSlug(result.slug)
    } catch (error) {
      const code = recipeErrorCode(error)
      // Ингредиент пропал (удалён в другой вкладке) — подсветим его строку.
      const unknown = code === 'unknown_ingredient' ? recipeErrorValues(error) : []
      const indexes = getValues('lines').flatMap((line, index) =>
        line.ingredient && unknown.includes(line.ingredient.slug) ? [index] : [],
      )
      indexes.forEach((index, order) =>
        setError(
          `lines.${index}.ingredient` as Path<FormValues>,
          { message: 'ingredientGone' },
          { shouldFocus: order === 0 },
        ),
      )
      if (indexes.length === 0) setServerError(code)
    }
  })

  const select = (
    id: string,
    label: string,
    field: 'glass' | 'method' | 'difficulty',
    options: [string, string][],
  ) => (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      <select id={id} className={INPUT_CLASS} {...register(field)}>
        <option value="">{t('recipes.notSet')}</option>
        {options.map(([value, name]) => (
          <option key={value} value={value}>
            {name}
          </option>
        ))}
      </select>
    </div>
  )

  return (
    <form onSubmit={(event) => void submit(event)} noValidate className="flex flex-col gap-8">
      <div className="grid gap-4 sm:grid-cols-[2fr_1fr]">
        <div className="flex flex-col gap-1">
          <label htmlFor={ids.name} className="text-sm font-medium">
            {t('recipes.name')}
          </label>
          <input
            id={ids.name}
            className={INPUT_CLASS}
            maxLength={150}
            aria-invalid={errors.name ? true : undefined}
            aria-describedby={errors.name ? `${ids.name}-error` : undefined}
            {...register('name')}
          />
          <ErrorText id={`${ids.name}-error`} error={errors.name} />
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor={ids.locale} className="text-sm font-medium">
            {t('recipes.language')}
          </label>
          <select
            id={ids.locale}
            className={INPUT_CLASS}
            aria-describedby={ids.localeHint}
            {...register('locale')}
          >
            {LANGUAGES.map((code) => (
              <option key={code} value={code}>
                {LANGUAGE_NAMES[code]}
              </option>
            ))}
          </select>
          <p id={ids.localeHint} className="text-xs text-muted">
            {t('recipes.languageHint')}
          </p>
        </div>
      </div>

      <div className="flex flex-col gap-1">
        <label htmlFor={ids.description} className="text-sm font-medium">
          {t('recipes.description')}
        </label>
        <textarea
          id={ids.description}
          rows={3}
          maxLength={2000}
          className={INPUT_CLASS}
          aria-invalid={errors.description ? true : undefined}
          aria-describedby={errors.description ? `${ids.description}-error` : undefined}
          {...register('description')}
        />
        <ErrorText id={`${ids.description}-error`} error={errors.description} />
      </div>

      <fieldset
        className="flex flex-col gap-4"
        aria-describedby={linesError ? `${ids.ingredients}-error` : undefined}
      >
        <legend className="mb-2 text-xl font-semibold">{t('recipes.ingredients')}</legend>
        {/* Без 18+ алкогольные в поиске не найдутся — не создавайте их дубли. */}
        <AlcoholHiddenNotice />
        <ol className="flex flex-col gap-4">
          {lines.fields.map((field, index) => {
            const number = index + 1
            const lineErrors = errors.lines?.[index]
            return (
              <li
                key={field.id}
                className="flex flex-col gap-3 rounded-2xl border border-border p-3"
              >
                <Controller
                  control={control}
                  name={`lines.${index}.ingredient`}
                  render={({ field: ingredient, fieldState }) => (
                    <IngredientSelect
                      fieldRef={ingredient.ref}
                      number={number}
                      value={ingredient.value}
                      onChange={ingredient.onChange}
                      error={fieldState.error}
                      locale={language}
                    />
                  )}
                />
                <div className="flex flex-wrap items-end gap-3">
                  <div className="flex w-28 flex-col gap-1">
                    <label htmlFor={`${field.id}-amount`} className="text-sm">
                      {t('recipes.amount')}
                    </label>
                    <input
                      id={`${field.id}-amount`}
                      inputMode="decimal"
                      aria-label={t('recipes.amountLabel', { number })}
                      aria-invalid={lineErrors?.amount ? true : undefined}
                      aria-describedby={lineErrors?.amount ? `${field.id}-amount-error` : undefined}
                      className={INPUT_CLASS}
                      {...register(`lines.${index}.amount`)}
                    />
                  </div>
                  <div className="flex w-40 flex-col gap-1">
                    <label htmlFor={`${field.id}-unit`} className="text-sm">
                      {t('recipes.unit')}
                    </label>
                    <select
                      id={`${field.id}-unit`}
                      aria-label={t('recipes.unitLabel', { number })}
                      aria-invalid={lineErrors?.unit ? true : undefined}
                      aria-describedby={lineErrors?.unit ? `${field.id}-unit-error` : undefined}
                      className={INPUT_CLASS}
                      {...register(`lines.${index}.unit`)}
                    >
                      <option value="">{t('recipes.noUnit')}</option>
                      {RECIPE_UNITS.map((unit) => (
                        <option key={unit} value={unit}>
                          {t(`units.${unit}` as 'units.ml', { count: 1 })}
                        </option>
                      ))}
                    </select>
                  </div>
                  <label className="flex items-center gap-2 pb-2 text-sm">
                    <input type="checkbox" {...register(`lines.${index}.is_optional`)} />
                    {t('recipes.optional')}
                  </label>
                  {lines.fields.length > 1 && (
                    <button
                      type="button"
                      onClick={() => lines.remove(index)}
                      aria-label={t('recipes.removeIngredient', { number })}
                      className="link ml-auto pb-2 text-sm text-warning"
                    >
                      ×
                    </button>
                  )}
                </div>
                <ErrorText id={`${field.id}-amount-error`} error={lineErrors?.amount} />
                <ErrorText id={`${field.id}-unit-error`} error={lineErrors?.unit} />
              </li>
            )
          })}
        </ol>
        <ErrorText id={`${ids.ingredients}-error`} error={linesError} />
        {lines.fields.length < MAX_RECIPE_LINES && (
          <button
            type="button"
            onClick={() => lines.append(EMPTY_LINE)}
            className="btn btn-secondary self-start px-3 py-1 text-sm"
          >
            {t('recipes.addIngredient')}
          </button>
        )}
      </fieldset>

      <fieldset className="flex flex-col gap-3">
        <legend className="mb-2 text-xl font-semibold">{t('recipes.steps')}</legend>
        <ol className="flex flex-col gap-3">
          {steps.fields.map((field, index) => (
            <li key={field.id} className="flex items-start gap-2">
              <div className="flex w-full flex-col gap-1">
                <textarea
                  rows={2}
                  maxLength={500}
                  aria-label={t('recipes.step', { number: index + 1 })}
                  aria-invalid={errors.steps?.[index]?.text ? true : undefined}
                  aria-describedby={errors.steps?.[index]?.text ? `${field.id}-error` : undefined}
                  className={INPUT_CLASS}
                  {...register(`steps.${index}.text`)}
                />
                <ErrorText id={`${field.id}-error`} error={errors.steps?.[index]?.text} />
              </div>
              {steps.fields.length > 1 && (
                <button
                  type="button"
                  onClick={() => steps.remove(index)}
                  aria-label={t('recipes.removeStep', { number: index + 1 })}
                  className="link px-2 py-2 text-warning"
                >
                  ×
                </button>
              )}
            </li>
          ))}
        </ol>
        {steps.fields.length < MAX_RECIPE_STEPS && (
          <button
            type="button"
            onClick={() => steps.append({ text: '' })}
            className="btn btn-secondary self-start px-3 py-1 text-sm"
          >
            {t('recipes.addStep')}
          </button>
        )}
      </fieldset>

      <fieldset className="grid gap-4 sm:grid-cols-3">
        <legend className="mb-2 text-xl font-semibold">{t('recipes.details')}</legend>
        {select(
          ids.glass,
          t('recipes.glass'),
          'glass',
          (glasses.data ?? []).map((item) => [item.slug, item.name]),
        )}
        {select(
          ids.method,
          t('recipes.method'),
          'method',
          (methods.data ?? []).map((item) => [item.slug, item.name]),
        )}
        {select(ids.difficulty, t('recipes.difficulty'), 'difficulty', [
          ['1', t('difficulty.1')],
          ['2', t('difficulty.2')],
          ['3', t('difficulty.3')],
        ])}
      </fieldset>

      {serverError && (
        <div
          ref={errorBox}
          tabIndex={-1}
          role="alert"
          className="rounded-xl border border-warning/50 px-3 py-2 text-sm text-warning"
        >
          {t(`recipes.errors.${serverError}` as 'recipes.errors.failed', {
            defaultValue: t('recipes.errors.failed'),
          })}
        </div>
      )}
      {blocker.state === 'blocked' && (
        <LeaveWarning onLeave={() => blocker.proceed()} onStay={() => blocker.reset()} />
      )}
      <button type="submit" disabled={isSubmitting} className="btn btn-primary self-start">
        {recipe ? t('recipes.save') : t('recipes.create')}
      </button>
    </form>
  )
}

/**
 * Выбор ингредиента строки: поиск по публичным и своим; если нужного нет — тут же
 * создать свой. Выбранный показывается названием с кнопкой «Сменить».
 */
function IngredientSelect({
  fieldRef,
  number,
  value,
  onChange,
  error,
  locale,
}: {
  /** Ссылка для RHF: при ошибке отправки фокус уходит на эту строку. */
  fieldRef: (element: HTMLElement | null) => void
  number: number
  value: Chosen | null
  onChange: (value: Chosen | null) => void
  error: FieldError | undefined
  locale: Language
}) {
  const { t } = useTranslation()
  const ids = { input: useId(), hint: useId(), error: useId() }
  const [query, setQuery] = useState('')
  const [debounced, setDebounced] = useState('')
  const [creating, setCreating] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const changeButton = useRef<HTMLButtonElement>(null)
  const focusNext = useRef<'input' | 'change' | null>(null)
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(query.trim()), 250)
    return () => clearTimeout(timer)
  }, [query])
  useEffect(() => {
    if (focusNext.current === 'input') input.current?.focus()
    if (focusNext.current === 'change') changeButton.current?.focus()
    focusNext.current = null
  }, [value])
  const results = useIngredients(
    { q: debounced, page_size: 8 },
    { enabled: !value && debounced.length >= MIN_QUERY_LENGTH, keepPrevious: false },
  )

  const choose = (chosen: Chosen) => {
    focusNext.current = 'change'
    setQuery('')
    setDebounced('')
    setCreating(false)
    onChange(chosen)
  }

  if (value) {
    return (
      <div className="flex flex-wrap items-center gap-3">
        <span className="font-medium">{value.name}</span>
        {value.is_private && (
          <span className="rounded-full border border-border px-2 text-xs text-muted">
            {t('recipes.ownBadge')}
          </span>
        )}
        <button
          ref={(element) => {
            changeButton.current = element
            fieldRef(element)
          }}
          type="button"
          onClick={() => {
            focusNext.current = 'input'
            onChange(null)
          }}
          aria-label={t('recipes.changeLabel', { number })}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? ids.error : undefined}
          className="link text-sm"
        >
          {t('recipes.change')}
        </button>
        <ErrorText id={ids.error} error={error} />
      </div>
    )
  }

  const searching = debounced.length >= MIN_QUERY_LENGTH
  return (
    <div className="flex flex-col gap-2">
      <label htmlFor={ids.input} className="text-sm font-medium">
        {t('recipes.ingredient', { number })}
      </label>
      <input
        ref={(element) => {
          input.current = element
          fieldRef(element)
        }}
        id={ids.input}
        type="search"
        value={query}
        autoComplete="off"
        onChange={(event) => setQuery(event.target.value)}
        aria-invalid={error ? true : undefined}
        aria-describedby={`${ids.hint}${error ? ` ${ids.error}` : ''}`}
        className={INPUT_CLASS}
      />
      <p id={ids.hint} className="text-xs text-muted">
        {t('recipes.searchHint')}
      </p>
      <ErrorText id={ids.error} error={error} />
      {searching && results.data && (
        <ul className="flex flex-col gap-1" aria-live="polite">
          {results.data.items.length === 0 && (
            <li className="text-sm text-muted">{t('recipes.noResults')}</li>
          )}
          {results.data.items.map((item) => (
            <li key={item.slug}>
              <button
                type="button"
                onClick={() =>
                  choose({ slug: item.slug, name: item.name, is_private: item.is_private })
                }
                className="w-full rounded-lg px-2 py-1 text-left hover:bg-surface"
              >
                {item.name}
                {item.is_private && (
                  <span className="ml-2 text-xs text-muted">{t('recipes.ownBadge')}</span>
                )}
              </button>
            </li>
          ))}
        </ul>
      )}
      {searching &&
        results.data &&
        (creating ? (
          <NewIngredientForm
            name={query.trim()}
            locale={locale}
            onCreated={choose}
            onCancel={() => setCreating(false)}
          />
        ) : (
          <button
            type="button"
            onClick={() => setCreating(true)}
            className="link self-start text-sm"
          >
            {t('recipes.createOwn', { name: query.trim() })}
          </button>
        ))}
    </div>
  )
}

/** Свой ингредиент прямо из формы рецепта: название, алкогольный ли, крепость. */
function NewIngredientForm({
  name: initialName,
  locale,
  onCreated,
  onCancel,
}: {
  name: string
  locale: Language
  onCreated: (chosen: Chosen) => void
  onCancel: () => void
}) {
  const { t } = useTranslation()
  const actions = useRecipeActions()
  const ids = { name: useId(), abv: useId(), group: useId() }
  const [name, setName] = useState(initialName)
  const [alcoholic, setAlcoholic] = useState(false)
  const [abv, setAbv] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const nameInput = useRef<HTMLInputElement>(null)
  const { includeAlcoholic } = useAgeGate()
  useEffect(() => nameInput.current?.focus(), [])

  const create = async () => {
    const abvValue = alcoholic ? parseAmount(abv) : null
    if (!name.trim()) return setError('required')
    if (abvValue !== null && !(abvValue >= 0 && abvValue <= 100)) return setError('abvInvalid')
    setBusy(true)
    setError(null)
    try {
      const created = await actions.createIngredient({
        locale,
        name: name.trim(),
        category: null,
        is_alcoholic: alcoholic,
        abv: abvValue,
      })
      onCreated({ slug: created.slug, name: created.name, is_private: true })
    } catch (caught) {
      setError(recipeErrorCode(caught))
      setBusy(false)
    }
  }

  // Не <form>: вложенные формы недопустимы, Enter в поле не отправляет рецепт.
  return (
    <div
      role="group"
      aria-labelledby={ids.group}
      className="flex flex-col gap-3 rounded-xl border border-border p-3"
    >
      <p id={ids.group} className="text-sm font-medium">
        {t('recipes.newIngredient')}
      </p>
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
          onKeyDown={(event) => {
            if (event.key === 'Enter') {
              event.preventDefault()
              void create()
            }
          }}
          className={INPUT_CLASS}
        />
      </div>
      {/* Алкогольное — только после 18+ (сервер без него не примет). */}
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
      {error && (
        <p role="alert" className="text-sm text-warning">
          {t(`recipes.errors.${error}` as 'recipes.errors.failed', {
            defaultValue: t('recipes.errors.failed'),
          })}
        </p>
      )}
      <div className="flex items-center gap-3">
        <button
          type="button"
          disabled={busy}
          onClick={() => void create()}
          className="btn btn-secondary px-3 py-1 text-sm disabled:opacity-50"
        >
          {t('recipes.createIngredient')}
        </button>
        <button type="button" onClick={onCancel} className="link text-sm">
          {t('recipes.cancel')}
        </button>
      </div>
    </div>
  )
}

/** Уход со страницы с несохранёнными изменениями: уйти или остаться. */
function LeaveWarning({ onLeave, onStay }: { onLeave: () => void; onStay: () => void }) {
  const { t } = useTranslation()
  const stay = useRef<HTMLButtonElement>(null)
  useEffect(() => stay.current?.focus(), [])
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center gap-3 rounded-xl border border-warning/50 px-3 py-2 text-sm"
    >
      <span>{t('recipes.unsaved')}</span>
      <button ref={stay} type="button" onClick={onStay} className="btn btn-secondary px-3 py-1">
        {t('recipes.stay')}
      </button>
      <button type="button" onClick={onLeave} className="link text-warning">
        {t('recipes.leave')}
      </button>
    </div>
  )
}
