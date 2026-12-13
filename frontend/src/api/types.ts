// Типы ответов API каталога (backend/app/schemas/catalog.py).

export interface Named {
  slug: string
  name: string
  /** Перевода на язык запроса нет — показан другой язык. */
  is_fallback: boolean
}

export interface ReferenceItem extends Named {
  cocktail_count: number
}

export type TagKind = 'flavor' | 'occasion' | 'style'

export interface Tag extends Named {
  kind: TagKind
}

export interface Category extends Named {
  sort_order: number
}

export interface IngredientRef extends Named {
  is_alcoholic: boolean
  is_basic: boolean
  image_url: string | null
  /** Свой ингредиент (виден только владельцу). */
  is_private?: boolean
}

export interface Substitute extends IngredientRef {
  note: string | null
}

export interface RecipeLine {
  ingredient: IngredientRef
  amount: number | null
  unit: string | null
  amount_text: string | null
  is_optional: boolean
  substitutes: Substitute[]
}

export interface CocktailBrief extends Named {
  is_alcoholic: boolean
  image_url: string | null
  /** Свой рецепт (виден только владельцу). */
  is_private?: boolean
}

export interface CocktailSummary extends CocktailBrief {
  abv_estimate: number | null
  glass: Named | null
  method: Named | null
  difficulty: number | null
  popularity: number
  tags: Tag[]
}

export interface CocktailDetail extends CocktailSummary {
  description: string | null
  instructions: string[]
  content_is_fallback: boolean
  ingredients: RecipeLine[]
  /** Свой рецепт: id для правки в «Моих рецептах». */
  recipe_id?: number | null
}

export interface IngredientSummary extends IngredientRef {
  abv: number | null
  category: Named | null
  cocktail_count: number
}

export interface IngredientDetail extends IngredientSummary {
  description: string | null
  content_is_fallback: boolean
  substitutes: Substitute[]
  cocktails: CocktailBrief[]
}

export interface SearchResult {
  cocktails: CocktailBrief[]
  ingredients: IngredientRef[]
}

export interface UsedSubstitution {
  /** Ингредиент рецепта, которого нет в баре. */
  ingredient: IngredientRef
  /** Замена из бара. */
  substitute: IngredientRef
}

export interface MatchResult {
  cocktail: CocktailSummary
  missing: IngredientRef[]
  substitutions: UsedSubstitution[]
  matched: number
  required: number
}
