"""Схемы личных данных вошедшего: бар, избранное, оценки и заметки, список покупок."""

from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from app.core.constants import MAX_BAR_SIZE
from app.schemas.auth import Slug, StrictModel, no_control_chars
from app.schemas.catalog import CocktailBrief, IngredientRef, Named

NOTE_MAX_LENGTH = 2000
# Сколько коктейлей можно добавить в список покупок одним запросом.
MAX_SHOPPING_COCKTAILS = 20


class BarSlugs(StrictModel):
    ingredients: list[Slug] = Field(max_length=MAX_BAR_SIZE)


class BarState(BaseModel):
    ingredients: list[str] = Field(description="slug ингредиентов в порядке добавления")


class CocktailPersonal(BaseModel):
    """Личное к одному коктейлю: для карточки коктейля."""

    favorite: bool
    rating: int | None
    note: str | None
    shopping: list[str] = Field(
        description="slug ингредиентов этого коктейля, которые уже в списке покупок"
    )


Note = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=NOTE_MAX_LENGTH),
    AfterValidator(lambda value: no_control_chars(value, allow="\n\r\t")),
]


class RatingUpdate(StrictModel):
    """Оценка и заметка целиком: null или пустая заметка — убрать. Оба пустые —
    запись удаляется."""

    rating: int | None = Field(default=None, ge=1, le=5)
    note: Note | None = None


class RatingState(BaseModel):
    rating: int | None
    note: str | None


class ShoppingAdd(StrictModel):
    cocktails: list[Slug] = Field(min_length=1, max_length=MAX_SHOPPING_COCKTAILS)


class ShoppingItem(BaseModel):
    ingredient: IngredientRef
    category: Named | None
    cocktails: list[CocktailBrief] = Field(description="Для каких коктейлей нужен")


class ShoppingList(BaseModel):
    items: list[ShoppingItem] = Field(
        description="По категориям (в порядке категорий), внутри — по названию"
    )
    hidden_alcoholic: int = Field(
        description="Сколько алкогольных позиций скрыто без include_alcoholic=true"
    )


class ShoppingAdded(ShoppingList):
    added: list[str] = Field(description="slug ингредиентов, которых не было в списке")
