import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo } from 'react'
import { useAgeGate } from '../age-gate/context'
import { ApiError, apiGet, apiSend, type Page } from '../api/client'
import type { CocktailBrief, CocktailSummary, IngredientRef, Named } from '../api/types'
import { useUser } from '../auth/session'
import { barSettled, sessionGeneration } from '../bar/serverBarSync'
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

const cocktailKey = (slug: string, includeAlcoholic: boolean) =>
  ['me', 'cocktail', slug, includeAlcoholic] as const
const shoppingKey = (language: string, includeAlcoholic: boolean) =>
  ['me', 'shopping', language, { include_alcoholic: includeAlcoholic }] as const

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
  const { includeAlcoholic } = useAgeGate()
  return useQuery({
    queryKey: cocktailKey(slug, includeAlcoholic),
    queryFn: ({ signal }) =>
      apiGet<CocktailPersonal>(`/me/cocktails/${enc(slug)}`, {
        params: { include_alcoholic: includeAlcoholic },
        language,
        signal,
      }),
    enabled: user !== null,
  })
}

export function useShoppingList() {
  const user = useUser()
  const language = useLanguage()
  const { includeAlcoholic } = useAgeGate()
  const params = { include_alcoholic: includeAlcoholic }
  return useQuery({
    queryKey: shoppingKey(language, includeAlcoholic),
    queryFn: ({ signal }) =>
      apiGet<ShoppingList>('/me/shopping-list', { params, language, signal }),
    enabled: user !== null,
  })
}

/** Полный список покупок — отдельное сообщение: повтор тут не поможет. */
export function shoppingError(error: unknown): 'full' | 'error' {
  return error instanceof ApiError && error.detail === 'shopping_list_full' ? 'full' : 'error'
}

/** Изменения личных данных: после ответа сервера нужные запросы обновляются. */
export function usePersonalActions() {
  const queryClient = useQueryClient()
  const language = useLanguage()
  const { includeAlcoholic } = useAgeGate()

  return useMemo(() => {
    const options = { language }
    // Алкогольному коктейлю личное ставится только с 18+ (сервер иначе отвечает 451).
    const gated = { language, params: { include_alcoholic: includeAlcoholic } }
    const refresh = (...keys: string[]) =>
      Promise.all(keys.map((key) => queryClient.invalidateQueries({ queryKey: ['me', key] }))).then(
        () => undefined,
      )
    // Ответ пришёл после выхода или смены пользователя — в кеш его не кладём.
    const patchCocktail = (since: number, slug: string, patch: Partial<CocktailPersonal>) => {
      if (sessionGeneration() !== since) return
      queryClient.setQueryData<CocktailPersonal>(cocktailKey(slug, includeAlcoholic), (old) =>
        old ? { ...old, ...patch } : old,
      )
    }

    return {
      async setFavorite(slug: string, value: boolean) {
        const since = sessionGeneration()
        await apiSend<null>(
          value ? 'PUT' : 'DELETE',
          `/me/favorites/${enc(slug)}`,
          undefined,
          gated,
        )
        patchCocktail(since, slug, { favorite: value })
        await refresh('favorites')
      },
      async saveRating(slug: string, rating: number | null, note: string | null) {
        const since = sessionGeneration()
        const saved = await apiSend<{ rating: number | null; note: string | null }>(
          'PUT',
          `/me/ratings/${enc(slug)}`,
          { rating, note },
          gated,
        )
        patchCocktail(since, slug, saved)
        return saved
      },
      /** Недостающее для коктейлей — в список покупок. Возвращает добавленные позиции. */
      async addToShopping(cocktails: readonly string[]): Promise<ShoppingAdded> {
        // Недостающее сервер считает по бару: сначала пусть дойдут изменения бара.
        await barSettled()
        const since = sessionGeneration()
        const result = await apiSend<ShoppingAdded>(
          'POST',
          '/me/shopping-list',
          { cocktails },
          gated,
        )
        // Ответ — уже весь список: кладём его, а не перезапрашиваем.
        const { added: _added, ...list } = result
        if (sessionGeneration() !== since) return result
        queryClient.setQueryData<ShoppingList>(shoppingKey(language, includeAlcoholic), list)
        await refresh('cocktail')
        return result
      },
      /** Куплено: в бар и из списка. */
      async markBought(ingredient: string) {
        await barSettled()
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
