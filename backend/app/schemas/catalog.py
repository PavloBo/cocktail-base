"""Схемы ответов публичного API каталога.

name — на запрошенном языке; is_fallback=True, если перевода нет и показан другой язык
(английский, а если нет и его — любой имеющийся).
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.core.constants import MAX_BAR_SIZE, SLUG_PATTERN


class Named(BaseModel):
    slug: str
    name: str
    is_fallback: bool = False


class ReferenceItem(Named):
    """Значение справочника (бокал, метод) с числом видимых коктейлей."""

    cocktail_count: int = 0


class TagOut(Named):
    kind: Literal["flavor", "occasion", "style"]


class CategoryOut(Named):
    sort_order: int


class IngredientRef(Named):
    is_alcoholic: bool
    is_basic: bool
    image_url: str | None
    is_private: bool = Field(
        False, description="Свой приватный ингредиент (виден только владельцу)"
    )


class SubstituteOut(IngredientRef):
    note: str | None = Field(description="Примечание к замене на запрошенном языке")


class RecipeLine(BaseModel):
    ingredient: IngredientRef
    amount: float | None = Field(description="Количество в единицах unit; null — «по вкусу»")
    unit: str | None
    amount_text: str | None = Field(description="Исходная запись количества, если есть")
    is_optional: bool
    substitutes: list[SubstituteOut]


class CocktailBrief(Named):
    is_alcoholic: bool
    image_url: str | None
    is_private: bool = Field(False, description="Свой рецепт (виден только владельцу)")


class CocktailSummary(CocktailBrief):
    abv_estimate: float | None
    glass: Named | None
    method: Named | None
    difficulty: int | None
    popularity: int
    tags: list[TagOut]


class CocktailDetail(CocktailSummary):
    description: str | None
    instructions: list[str]
    content_is_fallback: bool = Field(
        False, description="Описание или шаги показаны на другом языке (перевода нет)"
    )
    ingredients: list[RecipeLine]
    recipe_id: int | None = Field(
        None, description="Свой рецепт: id для /me/recipes/{id} (правка, удаление)"
    )


class IngredientSummary(IngredientRef):
    abv: float | None
    category: Named | None
    cocktail_count: int = Field(description="Сколько видимых коктейлей используют ингредиент")


class IngredientDetail(IngredientSummary):
    description: str | None
    content_is_fallback: bool = Field(
        False, description="Описание показано на другом языке (перевода нет)"
    )
    substitutes: list[SubstituteOut]
    cocktails: list[CocktailBrief] = Field(
        description=(
            "Самые популярные коктейли с ингредиентом (не больше 12); все — "
            "GET /cocktails?ingredient=<slug>, их число — cocktail_count"
        )
    )


class Page[T](BaseModel):
    items: list[T]
    total: int
    page: int
    page_size: int


class SearchResult(BaseModel):
    cocktails: list[CocktailBrief]
    ingredients: list[IngredientRef]


class AgeGateError(BaseModel):
    detail: str
    age_gate: Literal[True] = True


class UsedSubstitution(BaseModel):
    ingredient: IngredientRef = Field(description="Ингредиент рецепта, которого нет в баре")
    substitute: IngredientRef = Field(description="Замена из бара")


class MatchResult(BaseModel):
    cocktail: CocktailSummary
    missing: list[IngredientRef] = Field(description="Чего не хватает (без опциональных)")
    substitutions: list[UsedSubstitution]
    matched: int = Field(description="Сколько обязательных ингредиентов есть (с заменами)")
    required: int = Field(description="Сколько всего обязательных (без базовых и опциональных)")


class MatchPage(Page[MatchResult]):
    counts: list[int] = Field(
        description="Сколько коктейлей без 0, 1, 2… ингредиентов (индекс — число недостающих)"
    )


class MatchRequest(BaseModel):
    # Лишние поля — ошибка, а не молчаливый игнор (заодно не разбираем мусор).
    model_config = ConfigDict(extra="forbid")

    ingredients: list[Annotated[str, StringConstraints(pattern=SLUG_PATTERN, max_length=100)]] = (
        Field(max_length=MAX_BAR_SIZE, description=f"Slug ингредиентов бара (до {MAX_BAR_SIZE})")
    )
    max_missing: int = Field(default=2, ge=0, le=2, description="Сколько может не хватать")
    missing: int | None = Field(
        default=None, ge=0, le=2, description="Только группу с ровно таким числом недостающих"
    )

    @model_validator(mode="after")
    def missing_within_limit(self) -> "MatchRequest":
        # Запрошенная группа важнее лимита: «только группу 2» при max_missing=0
        # отдаёт группу 2, а не молча пустую выдачу.
        if self.missing is not None and self.missing > self.max_missing:
            self.max_missing = self.missing
        return self
