"""Свои рецепты и свои ингредиенты (SPEC §4.8): приватные, видны только владельцу.

Рецепт пишется на одном языке (`locale`), без переводов; на других языках
показывается он же (как непереведённый контент каталога).
"""

from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, BaseModel, Field, StringConstraints, model_validator

from app.core.constants import DIFFICULTY_RANGE, GLASSES, METHODS, UNITS
from app.schemas.auth import LocaleCode, Slug, StrictModel, no_control_chars
from app.schemas.catalog import CocktailSummary, IngredientRef, Named

MAX_RECIPES = 100
MAX_OWN_INGREDIENTS = 100
MAX_RECIPE_LINES = 30
MAX_RECIPE_STEPS = 20
DESCRIPTION_MAX_LENGTH = 2000
STEP_MAX_LENGTH = 500

Glass = Literal[GLASSES]  # type: ignore[valid-type]
Method = Literal[METHODS]  # type: ignore[valid-type]
Unit = Literal[UNITS]  # type: ignore[valid-type]

Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=150),
    AfterValidator(no_control_chars),
]
# Шаг пишется в многострочном поле: перевод строки внутри шага допустим.
Step = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=STEP_MAX_LENGTH),
    AfterValidator(lambda value: no_control_chars(value, allow="\n\r")),
]
Description = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=DESCRIPTION_MAX_LENGTH),
    AfterValidator(lambda value: no_control_chars(value, allow="\n\r\t")),
]


class RecipeLineIn(StrictModel):
    ingredient: Slug = Field(description="Публичный или свой ингредиент")
    amount: Decimal | None = Field(
        None, gt=0, le=10000, max_digits=8, decimal_places=2, description="null — «по вкусу»"
    )
    unit: Unit | None = None
    is_optional: bool = False


class RecipeIn(StrictModel):
    locale: LocaleCode = Field(description="Язык, на котором написан рецепт")
    name: Name
    description: Description | None = None
    instructions: list[Step] = Field(default_factory=list, max_length=MAX_RECIPE_STEPS)
    glass: Glass | None = None
    method: Method | None = None
    difficulty: int | None = Field(None, ge=DIFFICULTY_RANGE[0], le=DIFFICULTY_RANGE[1])
    ingredients: list[RecipeLineIn] = Field(min_length=1, max_length=MAX_RECIPE_LINES)

    @model_validator(mode="after")
    def check_lines(self) -> Self:
        slugs = [line.ingredient for line in self.ingredients]
        if len(set(slugs)) != len(slugs):
            raise ValueError("an ingredient may appear in a recipe only once")
        for line in self.ingredients:
            if line.amount is not None and line.unit is None:
                raise ValueError("amount needs a unit")
            # Без количества единица ни к чему («по вкусу»), кроме «долить».
            if line.amount is None and line.unit not in (None, "top"):
                raise ValueError("a unit without an amount must be 'top' or none")
        return self


class RecipeLineOut(BaseModel):
    ingredient: IngredientRef
    amount: float | None
    unit: str | None
    is_optional: bool


class RecipeOut(BaseModel):
    """Рецепт для формы правки: как записан, без фолбэков и подстановок."""

    id: int
    slug: str = Field(description="Адрес карточки: /cocktails/{slug}")
    locale: str
    name: str
    description: str | None
    instructions: list[str]
    glass: str | None
    method: str | None
    difficulty: int | None
    is_alcoholic: bool
    ingredients: list[RecipeLineOut]


class RecipeItem(CocktailSummary):
    id: int


class RecipeList(BaseModel):
    items: list[RecipeItem] = Field(description="Новые сверху")
    hidden_alcoholic: int = Field(
        description="Сколько алкогольных рецептов скрыто без include_alcoholic=true"
    )


class OwnIngredientIn(StrictModel):
    locale: LocaleCode = Field(description="Язык названия")
    name: Name
    category: Slug | None = Field(None, description="Slug категории ингредиентов")
    is_alcoholic: bool = False
    abv: float | None = Field(None, ge=0, le=100, description="Крепость, %; только алкогольному")

    @model_validator(mode="after")
    def check_abv(self) -> Self:
        if self.abv and not self.is_alcoholic:
            raise ValueError("abv is only for alcoholic ingredients")
        return self


class OwnIngredientOut(IngredientRef):
    id: int
    locale: str
    abv: float | None
    category: Named | None
    recipe_count: int = Field(description="В скольких своих рецептах используется")
