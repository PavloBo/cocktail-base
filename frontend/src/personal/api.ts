import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo } from 'react'
import { useAgeGate } from '../age-gate/context'
import { apiGet, apiSend, type Page } from '../api/client'
import type { CocktailBrief, CocktailSummary, IngredientRef, Named } from '../api/types'
import { useUser } from '../auth/session'
import { useLanguage } from '../i18n/useLanguage'

/**
 * Личные данные вошедшего (SPEC §4.6–4.7): избранное, оценки и заметки, список
 * покупок. Ключи кеша начинаются с 'me' — при выходе они удаляются целиком.
 */

export interface BarState {
  ingredients: string[]
}

export interface CocktailPersonal {
  favorite: boolean
  rating: number | null
  note: string | null
  /** Ингредиенты этого коктейля, уже лежащие в списке покупок. */
  shopping: string[]
}

export interface FavoritesPage extends Page<CocktailSummary> {
  hidden_alcoholic: number
}

export interface ShoppingItem {
  ingredient: IngredientRef
  category: Named | null
  cocktails: CocktailBrief[]
}

export interface ShoppingList {
  items: ShoppingItem[]
  hidden_alcoholic: number
}

export interface ShoppingAdded extends ShoppingList {
  added: string[]
}

export const BAR_KEY = ['me', 'bar'] as const
const cocktailKey = (slug: string) => ['me', 'cocktail', slug] as const

const enc = encodeURIComponent

export function useFavorites(page: number) {
  const user = useUser()
  const language = useLanguage()
  const { includeAlcoholic } = useAgeGate()
  const params = { include_alcoholic: includeAlcoholic, page, page_size: 24 }
  return useQuery({
    queryKey: ['me', 'favorites', language, params],
    queryFn: ({ signal }) => apiGet<FavoritesPage>('/me/favorites', { params, language, signal }),
    enabled: user !== null,
    placeholderData: keepPreviousData,
  })
}

export function useCocktailPersonal(slug: string) {
  const user = useUser()
  const language = useLanguage()
  return useQuery({
    queryKey: cocktailKey(slug),
    queryFn: ({ signal }) =>
      apiGet<CocktailPersonal>(`/me/cocktails/${enc(slug)}`, { language, signal }),
    enabled: user !== null,
  })
}

export function useShoppingList() {
  const user = useUser()
  const language = useLanguage()
  const { includeAlcoholic } = useAgeGate()
  const params = { include_alcoholic: includeAlcoholic }
  return useQuery({
    queryKey: ['me', 'shopping', language, params],
    queryFn: ({ signal }) =>
      apiGet<ShoppingList>('/me/shopping-list', { params, language, signal }),
    enabled: user !== null,
  })
}

/** Изменения личных данных: после ответа сервера нужные запросы обновляются. */
export function usePersonalActions() {
  const queryClient = useQueryClient()
  const language = useLanguage()
  const { includeAlcoholic } = useAgeGate()

  return useMemo(() => {
    const options = { language }
    const refresh = (...keys: string[]) =>
      Promise.all(keys.map((key) => queryClient.invalidateQueries({ queryKey: ['me', key] }))).then(
        () => undefined,
      )
    const patchCocktail = (slug: string, patch: Partial<CocktailPersonal>) =>
      queryClient.setQueryData<CocktailPersonal>(cocktailKey(slug), (old) =>
        old ? { ...old, ...patch } : old,
      )

    return {
      async setFavorite(slug: string, value: boolean) {
        await apiSend<null>(
          value ? 'PUT' : 'DELETE',
          `/me/favorites/${enc(slug)}`,
          undefined,
          options,
        )
        patchCocktail(slug, { favorite: value })
        await refresh('favorites')
      },
      async saveRating(slug: string, rating: number | null, note: string | null) {
        const saved = await apiSend<{ rating: number | null; note: string | null }>(
          'PUT',
          `/me/ratings/${enc(slug)}`,
          { rating, note },
          options,
        )
        patchCocktail(slug, saved)
        return saved
      },
      /** Недостающее для коктейлей — в список покупок. Возвращает добавленные позиции. */
      async addToShopping(cocktails: readonly string[]): Promise<ShoppingAdded> {
        const result = await apiSend<ShoppingAdded>(
          'POST',
          '/me/shopping-list',
          { cocktails },
          { ...options, params: { include_alcoholic: includeAlcoholic } },
        )
        await refresh('shopping', 'cocktail')
        return result
      },
      /** Куплено: в бар и из списка. */
      async markBought(ingredient: string) {
        await apiSend<null>(
          'POST',
          `/me/shopping-list/${enc(ingredient)}/bought`,
          undefined,
          options,
        )
        await refresh('shopping', 'bar', 'cocktail')
      },
      async removeFromShopping(ingredient: string) {
        await apiSend<null>('DELETE', `/me/shopping-list/${enc(ingredient)}`, undefined, options)
        await refresh('shopping', 'cocktail')
      },
      async clearShopping() {
        await apiSend<null>('DELETE', '/me/shopping-list', undefined, options)
        await refresh('shopping', 'cocktail')
      },
    }
  }, [queryClient, language, includeAlcoholic])
}
