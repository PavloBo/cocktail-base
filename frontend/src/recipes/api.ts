import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo } from 'react'
import { useAgeGate } from '../age-gate/context'
import { ApiError, apiGet, apiSend } from '../api/client'
import type { CocktailSummary, IngredientRef, Named } from '../api/types'
import { useUser } from '../auth/session'
import type { Language } from '../i18n/languages'
import { useLanguage } from '../i18n/useLanguage'

/**
 * Свои рецепты и свои ингредиенты (SPEC §4.8). Карточка своего рецепта — обычная
 * карточка коктейля (`/cocktails/:slug`); здесь — список, форма и изменения.
 * Ключи кеша начинаются с 'me' — при выходе они удаляются целиком.
 */

/** Единицы рецепта — как UNITS в API. */
export const RECIPE_UNITS = [
  'ml',
  'g',
  'tsp',
  'tbsp',
  'dash',
  'drop',
  'splash',
  'pinch',
  'part',
  'piece',
  'slice',
  'wedge',
  'twist',
  'peel',
  'cube',
  'sprig',
  'leaf',
  'scoop',
  'top',
] as const

export type RecipeUnit = (typeof RECIPE_UNITS)[number]

export interface RecipeLineInput {
  ingredient: string
  amount: number | null
  unit: RecipeUnit | null
  is_optional: boolean
}

export interface RecipeInput {
  locale: Language
  name: string
  description: string | null
  instructions: string[]
  glass: string | null
  method: string | null
  difficulty: number | null
  ingredients: RecipeLineInput[]
}

export interface Recipe extends Omit<RecipeInput, 'ingredients'> {
  id: number
  slug: string
  is_alcoholic: boolean
  ingredients: {
    ingredient: IngredientRef
    amount: number | null
    unit: RecipeUnit | null
    is_optional: boolean
  }[]
}

export interface RecipeItem extends CocktailSummary {
  id: number
}

export interface RecipeList {
  items: RecipeItem[]
  hidden_alcoholic: number
}

export interface OwnIngredientInput {
  locale: Language
  name: string
  category: string | null
  is_alcoholic: boolean
  abv: number | null
}

export interface OwnIngredient extends IngredientRef {
  id: number
  locale: Language
  abv: number | null
  category: Named | null
  recipe_count: number
}

export const MAX_RECIPE_LINES = 30
export const MAX_RECIPE_STEPS = 20

/** Код ошибки рецепта для сообщения: лимит, занятый ингредиент, неизвестная ссылка. */
export function recipeErrorCode(error: unknown): string {
  if (!(error instanceof ApiError)) return 'failed'
  const detail = error.detail
  if (typeof detail === 'string') return detail
  if (detail && typeof detail === 'object' && 'code' in detail) return String(detail.code)
  return error.status === 404 ? 'not_found' : 'failed'
}

/** Ссылки из ошибки 422 (`unknown_ingredient`): какие slug сервер не нашёл. */
export function recipeErrorValues(error: unknown): string[] {
  if (!(error instanceof ApiError)) return []
  const detail = error.detail
  if (detail && typeof detail === 'object' && 'values' in detail && Array.isArray(detail.values)) {
    return detail.values.map(String)
  }
  return []
}

export function useMyRecipes() {
  const user = useUser()
  const language = useLanguage()
  const { includeAlcoholic } = useAgeGate()
  const params = { include_alcoholic: includeAlcoholic }
  return useQuery({
    queryKey: ['me', 'recipes', language, params],
    queryFn: ({ signal }) => apiGet<RecipeList>('/me/recipes', { params, language, signal }),
    enabled: user !== null,
  })
}

export function useRecipe(id: number | null) {
  const user = useUser()
  const language = useLanguage()
  const { includeAlcoholic } = useAgeGate()
  const params = { include_alcoholic: includeAlcoholic }
  return useQuery({
    queryKey: ['me', 'recipe', id, language, params],
    queryFn: ({ signal }) => apiGet<Recipe>(`/me/recipes/${id}`, { params, language, signal }),
    enabled: user !== null && id !== null,
  })
}

export function useOwnIngredients() {
  const user = useUser()
  const language = useLanguage()
  const { includeAlcoholic } = useAgeGate()
  const params = { include_alcoholic: includeAlcoholic }
  return useQuery({
    queryKey: ['me', 'own-ingredients', language, params],
    queryFn: ({ signal }) =>
      apiGet<OwnIngredient[]>('/me/ingredients', { params, language, signal }),
    enabled: user !== null,
  })
}

/** Каталожные ответы, в которых видны свои записи: после изменений — заново. */
const VIEWER_QUERIES = new Set(['cocktail', 'ingredient', 'ingredients', 'match'])

export function useRecipeActions() {
  const queryClient = useQueryClient()
  const language = useLanguage()
  const { includeAlcoholic } = useAgeGate()
  return useMemo(() => {
    // Гейт 18+ действует и на свои записи: без него алкогольное не принимается.
    const options = { language, params: { include_alcoholic: includeAlcoholic } }
    const refresh = async () => {
      await Promise.all([
        queryClient.invalidateQueries({
          predicate: (query) =>
            query.queryKey[0] === 'me' || VIEWER_QUERIES.has(String(query.queryKey[0])),
        }),
      ])
    }
    const run =
      <A extends unknown[], T>(action: (...args: A) => Promise<T>) =>
      async (...args: A) => {
        try {
          const result = await action(...args)
          await refresh()
          return result
        } catch (error) {
          // Записи уже нет (удалена в другой вкладке) — список должен это узнать.
          if (error instanceof ApiError && error.status === 404) await refresh()
          throw error
        }
      }
    return {
      createRecipe: run((recipe: RecipeInput) =>
        apiSend<Recipe>('POST', '/me/recipes', recipe, options),
      ),
      updateRecipe: run((id: number, recipe: RecipeInput) =>
        apiSend<Recipe>('PUT', `/me/recipes/${id}`, recipe, options),
      ),
      deleteRecipe: run((id: number) =>
        apiSend<null>('DELETE', `/me/recipes/${id}`, undefined, options),
      ),
      createIngredient: run((ingredient: OwnIngredientInput) =>
        apiSend<OwnIngredient>('POST', '/me/ingredients', ingredient, options),
      ),
      updateIngredient: run((id: number, ingredient: OwnIngredientInput) =>
        apiSend<OwnIngredient>('PUT', `/me/ingredients/${id}`, ingredient, options),
      ),
      deleteIngredient: run((id: number) =>
        apiSend<null>('DELETE', `/me/ingredients/${id}`, undefined, options),
      ),
    }
  }, [queryClient, language, includeAlcoholic])
}
