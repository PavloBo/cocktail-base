import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, apiGet, apiSend, apiUpload, type Page, type QueryParams } from '../api/client'
import { SESSION_KEY, useUser } from '../auth/session'
import type { Language } from '../i18n/languages'
import { useLanguage } from '../i18n/useLanguage'
import type { RecipeUnit } from '../recipes/api'

/**
 * Админка (SPEC §2, §6): публичный контент на всех языках. Запросы идут с
 * `X-Viewer` — при истёкшем access-токене клиент обновит сессию; ключи кеша
 * кончаются id вошедшего, поэтому при выходе они удаляются вместе с личными.
 */

export const ADMIN_LOCALES = ['en', 'ru', 'uk'] as const satisfies readonly Language[]
export type AdminLocale = (typeof ADMIN_LOCALES)[number]
export type TranslationState = 'reviewed' | 'draft' | 'missing'

export interface AdminListItem {
  id: number
  slug: string
  name: string
  external_id: string | null
  is_alcoholic: boolean
  translations: Record<AdminLocale, TranslationState>
}

export interface CocktailTranslation {
  name: string
  description: string | null
  instructions: string[]
  is_reviewed: boolean
}

export interface AdminLine {
  ingredient: string
  amount: number | null
  unit: RecipeUnit | null
  amount_text: string | null
  is_optional: boolean
}

export interface AdminCocktailInput {
  slug: string
  translations: Partial<Record<AdminLocale, CocktailTranslation>>
  glass: string | null
  method: string | null
  difficulty: number | null
  abv_estimate: number | null
  popularity: number
  image_url: string | null
  is_alcoholic_override: boolean | null
  tags: string[]
  ingredients: AdminLine[]
}

export interface AdminCocktail extends AdminCocktailInput {
  id: number
  external_id: string | null
  is_alcoholic: boolean
  ingredients: (AdminLine & { ingredient_name: string })[]
  /** Что потеряют пользователи при удалении (избранное, оценки и заметки). */
  favorite_count: number
  rating_count: number
  updated_at: string
}

export interface IngredientTranslation {
  name: string
  description: string | null
  is_reviewed: boolean
}

export interface AdminIngredientInput {
  slug: string
  translations: Partial<Record<AdminLocale, IngredientTranslation>>
  category: string | null
  is_alcoholic: boolean
  abv: number | null
  is_basic: boolean
  image_url: string | null
}

export interface AdminIngredient extends AdminIngredientInput {
  id: number
  external_id: string | null
  cocktail_count: number
  /** В личных рецептах пользователей (тогда удалить нельзя). */
  private_recipe_count: number
  updated_at: string
}

export interface AdminCategoryInput {
  slug: string
  sort_order: number
  translations: Partial<Record<AdminLocale, string>>
}

export interface AdminCategory extends AdminCategoryInput {
  id: number
  ingredient_count: number
}

export const TAG_KINDS = ['flavor', 'occasion', 'style'] as const

export interface AdminTagInput {
  slug: string
  kind: (typeof TAG_KINDS)[number]
  translations: Partial<Record<AdminLocale, string>>
}

export interface AdminTag extends AdminTagInput {
  id: number
  cocktail_count: number
}

export interface AdminSubstitution {
  ingredient: string
  ingredient_name: string
  substitute: string
  substitute_name: string
  notes: Partial<Record<AdminLocale, string>>
}

export interface TranslationQueueItem {
  entity: 'cocktail' | 'ingredient'
  id: number
  slug: string
  source_name: string
  name: string | null
  state: 'draft' | 'missing'
}

export interface ImportStatus {
  state: 'idle' | 'running' | 'done' | 'failed'
  started_at: string | null
  finished_at: string | null
  summary: string | null
}

export interface AdminUser {
  id: number
  email: string
  display_name: string | null
  role: 'user' | 'admin'
  email_verified: boolean
  created_at: string
}

/** Ошибки, у которых есть свой текст (admin.errors.*). */
export const KNOWN_ERRORS = [
  'slug_taken',
  'unknown_ingredient',
  'unknown_tag',
  'unknown_category',
  'ingredient_in_use',
  'same_ingredient',
  'own_role',
  'import_running',
  'unsupported_image',
  'too_large',
  'invalid_input',
  'not_found',
  'conflict',
  'last_admin',
  'admin_required',
  'csrf_failed',
] as const

/** Код ошибки ответа: строка `detail` или `detail.code` (422 со списком значений). */
export function adminErrorCode(error: unknown): string | null {
  if (!error) return null
  if (error instanceof ApiError) {
    const { detail, status } = error
    if (typeof detail === 'string') return detail
    if (detail && typeof detail === 'object' && 'code' in detail) return String(detail.code)
    if (status === 413) return 'too_large'
    if (status === 422) return 'invalid_input'
  }
  return 'unknown'
}

/**
 * Что именно не так: значения из 422 «нет такого» (`unknown_ingredient` и т. п.)
 * или поля из ошибок проверки (`translations.en.name`).
 */
export function adminErrorValues(error: unknown): string[] {
  if (!(error instanceof ApiError) || !error.detail || typeof error.detail !== 'object') return []
  if (Array.isArray(error.detail)) {
    return error.detail.flatMap((item: unknown) => {
      if (!item || typeof item !== 'object' || !('loc' in item) || !Array.isArray(item.loc))
        return []
      return [item.loc.filter((part: unknown) => part !== 'body').join('.')]
    })
  }
  const values = (error.detail as { values?: unknown }).values
  return Array.isArray(values) ? values.map(String) : []
}

function useOptions() {
  const language = useLanguage()
  const user = useUser()
  return { language, viewer: user?.id ?? null }
}

function useAdminQuery<T>(name: string, path: string, params: QueryParams = {}, enabled = true) {
  const options = useOptions()
  return useQuery({
    queryKey: ['admin', name, path, params, options.language, options.viewer],
    queryFn: ({ signal }) => apiGet<T>(path, { ...options, params, signal }),
    enabled: enabled && options.viewer != null,
    placeholderData: keepPreviousData,
  })
}

export interface ListParams {
  q?: string
  page?: number
  pageSize?: number
}

export function useAdminList(
  entity: 'cocktails' | 'ingredients',
  { q, page = 1, pageSize = 50 }: ListParams,
) {
  return useAdminQuery<Page<AdminListItem>>(entity, `/admin/${entity}`, {
    q: q || undefined,
    page,
    page_size: pageSize,
  })
}

function useRecord<T>(entity: 'cocktails' | 'ingredients', id: number) {
  const options = useOptions()
  return useQuery({
    queryKey: ['admin', entity, id, options.viewer],
    queryFn: ({ signal }) => apiGet<T>(`/admin/${entity}/${id}`, { ...options, signal }),
    enabled: options.viewer != null,
  })
}

export const useAdminCocktail = (id: number) => useRecord<AdminCocktail>('cocktails', id)
export const useAdminIngredient = (id: number) => useRecord<AdminIngredient>('ingredients', id)

export const useAdminCategories = () =>
  useAdminQuery<AdminCategory[]>('categories', '/admin/categories')
export const useAdminTags = () => useAdminQuery<AdminTag[]>('tags', '/admin/tags')

export function useAdminSubstitutions(ingredient: string | null) {
  return useAdminQuery<AdminSubstitution[]>('substitutions', '/admin/substitutions', {
    ingredient: ingredient || undefined,
  })
}

export function useTranslationQueue(params: {
  entity: 'cocktail' | 'ingredient'
  locale: AdminLocale
  state: 'missing' | 'draft' | ''
  page: number
}) {
  return useAdminQuery<Page<TranslationQueueItem>>('translations', '/admin/translations', {
    entity: params.entity,
    locale: params.locale,
    state: params.state || undefined,
    page: params.page,
  })
}

export function useImportStatus() {
  const options = useOptions()
  return useQuery({
    queryKey: ['admin', 'import', options.viewer],
    queryFn: ({ signal }) => apiGet<ImportStatus>('/admin/import', { ...options, signal }),
    enabled: options.viewer != null,
    // Пока импорт идёт — спрашиваем, не закончился ли.
    refetchInterval: (query) => (query.state.data?.state === 'running' ? 3000 : false),
  })
}

export interface AnalyticsRow {
  value: string
  count: number
}

export interface AnalyticsReport {
  date_from: string
  date_to: string
  visitors: number
  pageviews: number
  pages_per_visitor: number
  days: { day: string; visitors: number; pageviews: number }[]
  pages: AnalyticsRow[]
  cocktails: AnalyticsRow[]
  ingredients: AnalyticsRow[]
  searches: AnalyticsRow[]
  empty_searches: AnalyticsRow[]
  filters: AnalyticsRow[]
  bar_ingredients: AnalyticsRow[]
  matches: number
  empty_matches: number
  referrers: AnalyticsRow[]
  utm_sources: AnalyticsRow[]
  utm_mediums: AnalyticsRow[]
  utm_campaigns: AnalyticsRow[]
  locales: AnalyticsRow[]
  devices: AnalyticsRow[]
  browsers: AnalyticsRow[]
  systems: AnalyticsRow[]
  countries: AnalyticsRow[]
  age_gate: AnalyticsRow[]
  signups: AnalyticsRow[]
  logins: AnalyticsRow[]
}

/** Отчёт статистики за период (даты YYYY-MM-DD по UTC, обе включительно). */
/** Отчёт за период; неверный период не запрашивается. */
export function useAnalytics(from: string, to: string, enabled: boolean) {
  return useAdminQuery<AnalyticsReport>('analytics', '/admin/analytics', { from, to }, enabled)
}

export function useAdminUsers(q: string, page: number) {
  return useAdminQuery<Page<AdminUser>>('users', '/admin/users', { q: q || undefined, page })
}

/** Изменение в админке: после успеха — весь кеш админки и каталога устарел. */
export function useAdminMutation<TArgs, TResult = unknown>(
  run: (args: TArgs, options: ReturnType<typeof useOptions>) => Promise<TResult>,
  {
    removes,
    changesContent = true,
  }: {
    /** Удаление записи (id в аргументе): её кеш — прочь, а не перезапрос уже удалённой. */
    removes?: 'cocktails' | 'ingredients'
    /** Меняет ли контент (загрузка фото — нет: до сохранения формы ничего не меняется). */
    changesContent?: boolean
  } = {},
) {
  const options = useOptions()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (args: TArgs) => run(args, options),
    onSuccess: (_result, args) => {
      if (removes) queryClient.removeQueries({ queryKey: ['admin', removes, args] })
      // Контент поменялся: устарели админка и публичный каталог, но не сессия и
      // не личные данные. Без ожидания — колбэки формы не ждут перезапросов.
      if (changesContent)
        void queryClient.invalidateQueries({
          predicate: ({ queryKey }) => queryKey[0] !== SESSION_KEY[0] && queryKey[0] !== 'me',
        })
    },
    onError: (error) => {
      // Права сняли, пока страница открыта: пусть сессия обновится, и раздел закроется.
      if (adminErrorCode(error) === 'admin_required')
        void queryClient.invalidateQueries({ queryKey: SESSION_KEY })
    },
  })
}

export const adminApi = {
  saveCocktail: (
    { id, body }: { id: number | null; body: AdminCocktailInput },
    options: ReturnType<typeof useOptions>,
  ) =>
    id == null
      ? apiSend<AdminCocktail>('POST', '/admin/cocktails', body, options)
      : apiSend<AdminCocktail>('PUT', `/admin/cocktails/${id}`, body, options),
  deleteCocktail: (id: number, options: ReturnType<typeof useOptions>) =>
    apiSend<null>('DELETE', `/admin/cocktails/${id}`, undefined, options),
  saveIngredient: (
    { id, body }: { id: number | null; body: AdminIngredientInput },
    options: ReturnType<typeof useOptions>,
  ) =>
    id == null
      ? apiSend<AdminIngredient>('POST', '/admin/ingredients', body, options)
      : apiSend<AdminIngredient>('PUT', `/admin/ingredients/${id}`, body, options),
  deleteIngredient: (id: number, options: ReturnType<typeof useOptions>) =>
    apiSend<null>('DELETE', `/admin/ingredients/${id}`, undefined, options),
  saveTaxonomy: (
    {
      kind,
      id,
      body,
    }: { kind: 'categories' | 'tags'; id: number | null; body: AdminCategoryInput | AdminTagInput },
    options: ReturnType<typeof useOptions>,
  ) =>
    id == null
      ? apiSend<unknown>('POST', `/admin/${kind}`, body, options)
      : apiSend<unknown>('PUT', `/admin/${kind}/${id}`, body, options),
  deleteTaxonomy: (
    { kind, id }: { kind: 'categories' | 'tags'; id: number },
    options: ReturnType<typeof useOptions>,
  ) => apiSend<null>('DELETE', `/admin/${kind}/${id}`, undefined, options),
  saveSubstitution: (
    {
      ingredient,
      substitute,
      notes,
    }: { ingredient: string; substitute: string; notes: AdminSubstitution['notes'] },
    options: ReturnType<typeof useOptions>,
  ) =>
    apiSend<AdminSubstitution>(
      'PUT',
      `/admin/substitutions/${ingredient}/${substitute}`,
      { notes },
      options,
    ),
  deleteSubstitution: (
    { ingredient, substitute }: { ingredient: string; substitute: string },
    options: ReturnType<typeof useOptions>,
  ) =>
    apiSend<null>('DELETE', `/admin/substitutions/${ingredient}/${substitute}`, undefined, options),
  startImport: (_: void, options: ReturnType<typeof useOptions>) =>
    apiSend<ImportStatus>('POST', '/admin/import', undefined, options),
  setRole: (
    { id, role }: { id: number; role: AdminUser['role'] },
    options: ReturnType<typeof useOptions>,
  ) => apiSend<AdminUser>('PUT', `/admin/users/${id}/role`, { role }, options),
  upload: (file: File, options: ReturnType<typeof useOptions>) =>
    apiUpload<{ url: string }>('/admin/uploads', file, options),
}
